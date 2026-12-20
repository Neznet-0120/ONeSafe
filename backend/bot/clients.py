"""Thin async clients: Telegram Bot API and the ONeSafe API. Plain httpx, no bot framework."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

log = logging.getLogger("onesafe.bot")
# The request never reached Telegram → safe to resend without duplicating a message.
RETRYABLE = (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)


class TelegramError(Exception):
    def __init__(self, description: str, code: int = 0, retry_after: int | None = None) -> None:
        super().__init__(description)
        self.code = code
        self.retry_after = retry_after


class Telegram:
    def __init__(
        self, token: str, *, transport: httpx.AsyncBaseTransport | None = None, base: str = "https://api.telegram.org"
    ) -> None:
        self.token = token
        self.base = base
        self.http = httpx.AsyncClient(timeout=httpx.Timeout(45.0, connect=10.0), transport=transport)

    async def close(self) -> None:
        await self.http.aclose()

    async def call(self, method: str, *, attempts: int = 4, **params: Any) -> Any:
        params = {k: v for k, v in params.items() if v is not None}
        for n in range(attempts):
            try:
                r = await self.http.post(f"{self.base}/bot{self.token}/{method}", json=params)
                break
            except RETRYABLE as exc:
                if n == attempts - 1:
                    raise TelegramError(f"network: {type(exc).__name__}") from None
                log.info("Telegram %s: %s, retry %d", method, type(exc).__name__, n + 1)
                await asyncio.sleep(1.5 * (n + 1))
        try:
            data = r.json()
        except ValueError:
            raise TelegramError(f"HTTP {r.status_code}", r.status_code) from None
        if not data.get("ok"):
            raise TelegramError(
                data.get("description", "error"),
                data.get("error_code", r.status_code),
                (data.get("parameters") or {}).get("retry_after"),
            )
        return data["result"]

    async def send(self, chat_id: int, text: str, markup: dict | None = None) -> Any:
        return await self.call(
            "sendMessage",
            chat_id=chat_id,
            text=text[:4096],
            parse_mode="HTML",
            reply_markup=markup,
            link_preview_options={"is_disabled": True},
        )

    async def download(self, file_id: str, max_bytes: int) -> bytes | None:
        """File bytes, or None when the file is larger than max_bytes."""
        info = await self.call("getFile", file_id=file_id)
        if (info.get("file_size") or 0) > max_bytes or not info.get("file_path"):
            return None
        for n in range(4):
            try:
                r = await self.http.get(f"{self.base}/file/bot{self.token}/{info['file_path']}")
                break
            except RETRYABLE:
                if n == 3:
                    raise TelegramError("network: download failed") from None
                await asyncio.sleep(1.5 * (n + 1))
        r.raise_for_status()
        return r.content if len(r.content) <= max_bytes else None


class ApiError(Exception):
    def __init__(self, status: int, code: str) -> None:
        super().__init__(f"{status} {code}")
        self.status = status
        self.code = code


class OneSafeApi:
    """Calls the ONeSafe backend on behalf of one Telegram user (client_id = HMAC of the user id)."""

    def __init__(self, base_url: str, bot_key: str, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.http = httpx.AsyncClient(
            base_url=base_url.rstrip("/"), timeout=httpx.Timeout(60.0, connect=5.0), transport=transport
        )
        self.bot_key = bot_key

    async def close(self) -> None:
        await self.http.aclose()

    def _headers(self, client_id: str) -> dict[str, str]:
        return {"X-Bot-Key": self.bot_key, "X-Client-Id": client_id, "X-Device-Id": client_id}

    async def _req(self, method: str, url: str, client_id: str, **kw) -> Any:
        try:
            r = await self.http.request(method, url, headers=self._headers(client_id), **kw)
        except httpx.HTTPError:
            raise ApiError(0, "unavailable") from None
        if r.status_code >= 400:
            try:
                code = r.json()["error"]["code"]
            except (ValueError, KeyError, TypeError):
                code = "server_error"
            raise ApiError(r.status_code, code)
        return r.json()

    async def health(self) -> dict:
        r = await self.http.get("/api/health")
        return r.json()

    async def check(
        self, client_id: str, lang: str, text: str | None = None, image: tuple[bytes, str] | None = None
    ) -> dict:
        data = {"lang": lang}
        if text:
            data["text"] = text
        files = {"image": ("photo", image[0], image[1])} if image else None
        return await self._req("POST", "/api/check", client_id, data=data, files=files)

    async def voice(self, client_id: str, lang: str, audio: bytes, mime: str) -> dict:
        return await self._req(
            "POST", "/api/voice", client_id, data={"lang": lang}, files={"audio": ("voice", audio, mime)}
        )

    async def get_check(self, client_id: str, check_id: int) -> dict:
        return await self._req("GET", f"/api/checks/{check_id}", client_id)

    async def identifier(self, client_id: str, lang: str, value: str) -> dict:
        return await self._req("GET", "/api/identifier", client_id, params={"value": value, "lang": lang})

    async def web(self, client_id: str, lang: str, check_id: int) -> dict:
        return await self._req("POST", f"/api/checks/{check_id}/web", client_id, params={"lang": lang})

    async def chat(self, client_id: str, lang: str, messages: list[dict]) -> dict:
        return await self._req("POST", "/api/chat", client_id, json={"messages": messages, "lang": lang})

    async def pay_check(self, client_id: str, lang: str, value: str, pay_to: str) -> dict:
        body = {"value": value, "pay_to": pay_to, "lang": lang}
        return await self._req("POST", "/api/pay-check", client_id, json=body)

    async def report(self, client_id: str, lang: str, check: dict, channel: str) -> dict:
        body = {
            "check_id": check["check_id"],
            "scheme_type": check.get("scheme_type") or "other",
            "country": check.get("country"),
            "channel": channel,
            "lang": lang,
        }
        return await self._req("POST", "/api/reports", client_id, json=body)

    async def country(self, client_id: str, lang: str, code: str) -> dict:
        return await self._req("GET", f"/api/countries/{code}", client_id, params={"lang": lang})
