"""Gemini client: structured JSON generation, plain text, embeddings.

Reliability rules (spec 5.4):
- async client, hard timeout LLM_TIMEOUT_S;
- invalid JSON → one retry with "return only JSON";
- 429 on the primary key → retry on GEMINI_API_KEY_BACKUP;
- model-side errors (overload 5xx, quota 429, unknown model 404, bad request 400)
  → next model of LLM_MODELS, e.g. gemini-3.5-flash-lite → gemini-2.5-flash;
- anything else → LLMError, the caller switches to the rule-based fallback.
Plus a circuit breaker: after a network failure/timeout the LLM is skipped for
COOLDOWN_S so an offline demo answers instantly instead of waiting 20 s per call.
"""

from __future__ import annotations

import asyncio
import copy
import logging
import time
from collections.abc import Sequence
from typing import Any, TypeVar

import numpy as np
from pydantic import BaseModel, ValidationError

from app.config import settings

log = logging.getLogger("onesafe.llm")

T = TypeVar("T", bound=BaseModel)
COOLDOWN_S = 45.0
TIMEOUTS_TO_TRIP = 2  # one slow answer (a big screenshot) must not switch every user to the fallback


class LLMError(Exception):
    def __init__(self, message: str = "", *, next_model: bool = False) -> None:
        super().__init__(message)
        # True when another model of the chain may succeed (the error was specific to this model).
        self.next_model = next_model


def inline_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Pydantic JSON schema with $refs inlined and keys Gemini dislikes removed."""
    schema = model.model_json_schema()
    defs = schema.pop("$defs", {})

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                return walk(copy.deepcopy(defs[node["$ref"].split("/")[-1]]))
            out = {}
            for k, v in node.items():
                if k == "properties" and isinstance(v, dict):
                    # Field names are data, not metadata: a field called "title" must stay.
                    out[k] = {name: walk(sub) for name, sub in v.items()}
                elif k not in ("title", "default", "examples"):
                    out[k] = walk(v)
            return out
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    return walk(schema)


class GeminiClient:
    def __init__(self) -> None:
        self._clients: dict[str, Any] = {}
        self._down_until = 0.0
        self._no_thinking: set[str] = set()  # models that rejected thinking_config
        self._timeouts_in_row = 0
        self.last_ok_at: float | None = None  # time.time() of the last successful call (for /api/health)
        self.last_error: str | None = None

    # ------------------------------------------------------------ plumbing
    @property
    def enabled(self) -> bool:
        return settings.llm_enabled

    @property
    def available(self) -> bool:
        return self.enabled and time.monotonic() >= self._down_until

    def _client(self, key: str):
        if key not in self._clients:
            from google import genai
            from google.genai import types

            self._clients[key] = genai.Client(
                api_key=key,
                http_options=types.HttpOptions(
                    timeout=int(max(settings.LLM_TIMEOUT_S, settings.LLM_IMAGE_TIMEOUT_S) * 1000)
                ),
            )
        return self._clients[key]

    def _keys(self) -> list[str]:
        return [k for k in (settings.GEMINI_API_KEY, settings.GEMINI_API_KEY_BACKUP) if k]

    def _trip(self, reason: str) -> None:
        self._down_until = time.monotonic() + COOLDOWN_S
        log.warning("LLM unavailable (%s); using fallback for %.0fs", reason, COOLDOWN_S)

    @property
    def state(self) -> str:
        if not self.enabled:
            return "disabled"
        return "ok" if self.available else "cooling_down"

    def reset(self) -> None:
        self._down_until = 0.0
        self._no_thinking = set()
        self._timeouts_in_row = 0

    async def _call(self, fn_name: str, *, timeout: float | None = None, **kwargs) -> Any:
        """Call client.aio.models.<fn_name> with timeout and backup-key failover on 429."""
        if not self.available:
            raise LLMError("llm disabled or cooling down")
        from google.genai import errors as genai_errors

        last_exc: Exception | None = None
        keys = self._keys()
        retried_5xx = False
        i = 0
        while i < len(keys):
            fn = getattr(self._client(keys[i]).aio.models, fn_name)
            try:
                result = await asyncio.wait_for(fn(**kwargs), timeout=timeout or settings.LLM_TIMEOUT_S)
                self._timeouts_in_row = 0
                self.last_ok_at = time.time()
                return result
            except genai_errors.APIError as exc:
                last_exc = exc
                cfg = kwargs.get("config")
                if exc.code == 400 and getattr(cfg, "thinking_config", None) is not None:
                    # Not every model accepts thinking_budget (e.g. Gemini 3.x): drop it for good and retry.
                    log.warning(
                        "Model %s rejected thinking_config; retrying without it. Clear LLM_THINKING_BUDGET "
                        "in .env to silence this.",
                        kwargs.get("model"),
                    )
                    self._no_thinking.add(kwargs.get("model"))
                    kwargs["config"] = cfg.model_copy(update={"thinking_config": None})
                    continue
                if exc.code in (500, 502, 503, 504) and not retried_5xx:
                    # Google-side overload ("high demand") is usually momentary: one quick retry.
                    retried_5xx = True
                    log.info("Gemini %s, retrying once", exc.code)
                    await asyncio.sleep(1.0)
                    continue
                if exc.code == 429 and i == 0 and len(keys) > 1:
                    log.warning("429 on primary key, retrying with backup key")
                    i += 1
                    continue
                log.warning("Gemini API error %s (%s): %s", exc.code, kwargs.get("model"), str(exc)[:300])
                self.last_error = f"api {exc.code}"
                if exc.code in (401, 403):
                    self._trip(f"auth error {exc.code}")
                    raise LLMError(f"api error {exc.code}") from exc
                raise LLMError(f"api error {exc.code}", next_model=True) from exc
            except TimeoutError as exc:
                self._timeouts_in_row += 1
                self.last_error = "timeout"
                if self._timeouts_in_row >= TIMEOUTS_TO_TRIP:
                    self._trip(f"{self._timeouts_in_row} timeouts in a row")
                    self._timeouts_in_row = 0
                raise LLMError("timeout") from exc
            except Exception as exc:  # network errors, DNS, SSL… → most likely offline
                self.last_error = type(exc).__name__
                self._trip(type(exc).__name__)
                raise LLMError(str(exc)) from exc
        raise LLMError(f"all keys failed: {last_exc}")

    def _config(self, *, model: str, system: str | None, schema: type[BaseModel] | None, temperature: float):
        from google.genai import types

        kwargs: dict[str, Any] = {"temperature": temperature}
        if system:
            kwargs["system_instruction"] = system
        if schema is not None:
            kwargs["response_mime_type"] = "application/json"
            kwargs["response_json_schema"] = inline_schema(schema)
        if settings.LLM_THINKING_BUDGET is not None and model not in self._no_thinking:
            kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=settings.LLM_THINKING_BUDGET)
        return types.GenerateContentConfig(**kwargs)

    # ------------------------------------------------------------ public API
    @staticmethod
    def image_part(data: bytes, mime_type: str):
        from google.genai import types

        return types.Part.from_bytes(data=data, mime_type=mime_type)

    async def _over_models(self, run):
        """Run `run(model)` for each model of LLM_MODELS until one succeeds."""
        models = settings.LLM_MODELS or [settings.LLM_MODEL]
        last: LLMError | None = None
        for n, model in enumerate(models):
            try:
                return await run(model)
            except LLMError as exc:
                last = exc
                if not exc.next_model or n == len(models) - 1 or not self.available:
                    raise
                log.warning("Model %s failed (%s); trying %s", model, exc, models[n + 1])
        raise last or LLMError("no models configured")

    async def generate_json(
        self,
        contents: Sequence[Any],
        schema: type[T],
        *,
        system: str | None = None,
        temperature: float = 0.2,
        timeout: float | None = None,
    ) -> T:
        async def run(model: str) -> T:
            msgs = list(contents)
            config = self._config(model=model, system=system, schema=schema, temperature=temperature)
            for attempt in range(2):
                resp = await self._call("generate_content", model=model, contents=msgs, config=config, timeout=timeout)
                text = (getattr(resp, "text", None) or "").strip()
                try:
                    return schema.model_validate_json(_strip_fences(text))
                except ValidationError as exc:
                    if attempt == 0:
                        log.info("Invalid JSON from %s, retrying once", model)
                        msgs = msgs + ["Верни только JSON по схеме. Return only JSON matching the schema."]
                        continue
                    raise LLMError("invalid JSON after retry", next_model=True) from exc
            raise LLMError("unreachable")

        return await self._over_models(run)

    async def generate_text(
        self, contents: Sequence[Any], *, system: str | None = None, temperature: float = 0.0
    ) -> str:
        async def run(model: str) -> str:
            config = self._config(model=model, system=system, schema=None, temperature=temperature)
            resp = await self._call("generate_content", model=model, contents=list(contents), config=config)
            return (getattr(resp, "text", None) or "").strip()

        return await self._over_models(run)

    async def search(self, prompt: str, *, timeout: float | None = None) -> Any:
        """Gemini with Google Search grounding. Returns the raw response (text + grounding_metadata)."""
        from google.genai import types

        async def run(model: str) -> Any:
            config = self._config(model=model, system=None, schema=None, temperature=0.0)
            config = config.model_copy(update={"tools": [types.Tool(google_search=types.GoogleSearch())]})
            resp = await self._call("generate_content", model=model, contents=[prompt], config=config, timeout=timeout)
            if not (getattr(resp, "text", None) or "").strip():
                raise LLMError("empty search answer", next_model=True)
            return resp

        return await self._over_models(run)

    async def embed(self, texts: Sequence[str], *, task_type: str = "SEMANTIC_SIMILARITY") -> list[np.ndarray]:
        """Unit-normalized float32 vectors. Batches of 100 (API limit)."""
        from google.genai import types

        out: list[np.ndarray] = []
        cfg = types.EmbedContentConfig(task_type=task_type, output_dimensionality=settings.EMBED_DIM)
        items = [t[:8000] if t else " " for t in texts]
        for start in range(0, len(items), 100):
            resp = await self._call(
                "embed_content", model=settings.EMBED_MODEL, contents=items[start : start + 100], config=cfg
            )
            for e in resp.embeddings:
                v = np.asarray(e.values, dtype=np.float32)
                n = float(np.linalg.norm(v))
                out.append(v / n if n else v)
        if len(out) != len(items):
            raise LLMError("embedding count mismatch")
        return out

    async def embed_one(self, text: str, *, task_type: str = "SEMANTIC_SIMILARITY") -> np.ndarray | None:
        """Embedding or None (never raises) — similarity search is best-effort."""
        if not text.strip() or not self.available:
            return None
        try:
            return (await self.embed([text], task_type=task_type))[0]
        except LLMError as exc:
            log.info("Embedding failed: %s", exc)
            return None


def _strip_fences(text: str) -> str:
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    return text.strip()


llm = GeminiClient()
