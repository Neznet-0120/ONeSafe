"""GeminiClient behaviour with a fake SDK client: failover, JSON retry, circuit breaker."""

import asyncio
from types import SimpleNamespace

import pytest
from google.genai import errors as genai_errors

from app.config import settings
from app.schemas import Analysis
from app.services.llm import GeminiClient, LLMError

GOOD = '{"risk_level":"high","summary":"s","red_flags":[],"questions":["a","b","c"],"suggested_reply":"r"}'


class FakeModels:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    async def generate_content(self, **kw):
        self.calls.append(kw)
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return SimpleNamespace(text=item)


def make_client(monkeypatch, primary, backup=None, models=("m1",)):
    monkeypatch.setattr(settings, "LLM_MODELS", list(models))
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "k1")
    monkeypatch.setattr(settings, "GEMINI_API_KEY_BACKUP", "k2" if backup is not None else "")
    monkeypatch.setattr(settings, "LLM_DISABLED", False)
    monkeypatch.setattr(settings, "LLM_THINKING_BUDGET", 0)
    c = GeminiClient()
    fakes = {"k1": FakeModels(primary), "k2": FakeModels(backup or [])}
    c._client = lambda key: SimpleNamespace(aio=SimpleNamespace(models=fakes[key]))
    return c, fakes


def test_valid_json_and_real_config(monkeypatch):
    c, fakes = make_client(monkeypatch, [GOOD])
    out = asyncio.run(c.generate_json(["prompt"], Analysis))
    assert out.risk_level == "high"
    cfg = fakes["k1"].calls[0]["config"]  # a real types.GenerateContentConfig
    assert cfg.response_mime_type == "application/json"
    assert "$ref" not in str(cfg.response_json_schema)
    assert cfg.thinking_config.thinking_budget == 0


def test_invalid_json_retried_once(monkeypatch):
    c, fakes = make_client(monkeypatch, ["not json", GOOD])
    assert asyncio.run(c.generate_json(["p"], Analysis)).summary == "s"
    assert "Верни только JSON" in fakes["k1"].calls[1]["contents"][-1]
    c, _ = make_client(monkeypatch, ["bad", "still bad"])
    with pytest.raises(LLMError):
        asyncio.run(c.generate_json(["p"], Analysis))


def test_429_fails_over_to_backup_key(monkeypatch):
    c, fakes = make_client(monkeypatch, [genai_errors.ClientError(429, {"error": {"message": "quota"}})], [GOOD])
    assert asyncio.run(c.generate_json(["p"], Analysis)).risk_level == "high"
    assert len(fakes["k2"].calls) == 1


def test_network_error_trips_breaker(monkeypatch):
    c, fakes = make_client(monkeypatch, [ConnectionError("offline"), GOOD])
    with pytest.raises(LLMError):
        asyncio.run(c.generate_json(["p"], Analysis))
    assert not c.available  # cooling down: next calls skip the network
    with pytest.raises(LLMError):
        asyncio.run(c.generate_json(["p"], Analysis))
    assert len(fakes["k1"].calls) == 1
    c.reset()
    assert asyncio.run(c.generate_json(["p"], Analysis)).risk_level == "high"


def test_thinking_config_rejected_is_dropped(monkeypatch):
    bad = genai_errors.ClientError(400, {"error": {"message": "Request contains an invalid argument."}})
    c, fakes = make_client(monkeypatch, [bad, GOOD, GOOD])
    assert asyncio.run(c.generate_json(["p"], Analysis)).risk_level == "high"
    assert fakes["k1"].calls[0]["config"].thinking_config is not None
    assert fakes["k1"].calls[1]["config"].thinking_config is None
    asyncio.run(c.generate_json(["p"], Analysis))
    assert fakes["k1"].calls[2]["config"].thinking_config is None  # remembered


def test_503_retried_once(monkeypatch):
    busy = genai_errors.ServerError(503, {"error": {"message": "high demand"}})
    c, fakes = make_client(monkeypatch, [busy, GOOD])
    assert asyncio.run(c.generate_json(["p"], Analysis)).risk_level == "high"
    c, _ = make_client(monkeypatch, [busy, busy])
    with pytest.raises(LLMError):
        asyncio.run(c.generate_json(["p"], Analysis))
    assert c.available  # overload is not an outage: no circuit-breaker trip


def test_model_chain_falls_through_on_overload(monkeypatch):
    busy = genai_errors.ServerError(503, {"error": {"message": "high demand"}})
    c, fakes = make_client(monkeypatch, [busy, busy, GOOD], models=("lite", "flash"))
    assert asyncio.run(c.generate_json(["p"], Analysis)).risk_level == "high"
    assert [k["model"] for k in fakes["k1"].calls] == ["lite", "lite", "flash"]


def test_model_chain_stops_on_network_error(monkeypatch):
    c, fakes = make_client(monkeypatch, [ConnectionError("offline"), GOOD], models=("lite", "flash"))
    with pytest.raises(LLMError):
        asyncio.run(c.generate_json(["p"], Analysis))
    assert len(fakes["k1"].calls) == 1  # offline: don't waste time on the next model


def test_thinking_drop_is_per_model(monkeypatch):
    bad = genai_errors.ClientError(400, {"error": {"message": "Request contains an invalid argument."}})
    c, fakes = make_client(monkeypatch, [bad, GOOD], models=("lite", "flash"))
    asyncio.run(c.generate_json(["p"], Analysis))
    assert c._no_thinking == {"lite"}
    assert c._config(model="flash", system=None, schema=None, temperature=0).thinking_config is not None


def test_single_timeout_does_not_trip_breaker(monkeypatch):
    c, fakes = make_client(monkeypatch, [TimeoutError(), GOOD, TimeoutError(), TimeoutError()])
    with pytest.raises(LLMError):
        asyncio.run(c.generate_json(["p"], Analysis))
    assert c.available and c.state == "ok"  # one slow answer: others keep using Gemini
    assert asyncio.run(c.generate_json(["p"], Analysis)).risk_level == "high"
    assert c.last_ok_at is not None
    for _ in range(2):  # success reset the counter: needs 2 more in a row
        with pytest.raises(LLMError):
            asyncio.run(c.generate_json(["p"], Analysis))
    assert not c.available and c.state == "cooling_down"
