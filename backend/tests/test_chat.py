"""/api/chat: rules without the LLM, LLM output handling, validation."""

import asyncio

import pytest

from app.schemas import ChatTurn
from app.services import chat
from app.services.chat import ChatLLMOut, detect_lang, looks_like_offer


def post(client, *texts, lang="tg"):
    msgs = [{"role": "user" if i % 2 == 0 else "bot", "text": x} for i, x in enumerate(texts)]
    return client.post("/api/chat", json={"messages": msgs, "lang": lang})


@pytest.mark.parametrize(
    ("text", "lang"),
    [
        ("салом брат чи хел", "tg"),
        ("rahmat katta", "tg"),
        ("kor dar Rossiya hast?", "tg"),
        ("Привет, как дела?", "ru"),
        ("ҷои кор ҳаст?", "tg"),
        ("hello, is this a scam?", "en"),
    ],
)
def test_detect_lang(text, lang):
    assert detect_lang(text, "tg") == lang


def test_one_shared_word_in_russian_text_is_russian_for_ru_users():
    assert detect_lang("ака, привет", "ru") == "ru"


@pytest.mark.parametrize(
    ("text", "offer"),
    [
        ("салом", False),
        ("проверь вакансию пожалуйста", False),
        ("Работа в Дубае, зарплата 2000$, нужно 500$ за визу на карту", True),
        ("дар Маскав склад кор ҳаст, барои оформление 3000 сомонӣ ба корт", True),
        ("позвоните +992 93 555 66 70", True),
    ],
)
def test_looks_like_offer(text, offer):
    assert looks_like_offer(text) is offer


def test_rules_greeting_thanks_and_ask(client):
    r = post(client, "салом бародар чи хел")
    assert r.status_code == 200
    body = r.json()
    assert body["intent"] == "chat" and body["fallback"] is True and body["ad_text"] is None
    assert body["reply"] == chat.TEMPLATES["greet"]["tg"] and body["reply_lang"] == "tg"

    assert post(client, "Спасибо большое!").json()["reply"] == chat.TEMPLATES["thanks"]["ru"]
    assert post(client, "проверь вакансию", lang="ru").json()["reply"] == chat.TEMPLATES["ask"]["ru"]


def test_rules_offer_goes_to_check(client):
    text = "Работа в Москве на складе, 150 000 руб, оформление 3000 сомони на карту"
    body = post(client, text, lang="ru").json()
    assert body["intent"] == "check" and body["ad_text"] == text


def test_validation(client):
    assert client.post("/api/chat", json={"messages": [], "lang": "tg"}).status_code == 400
    assert post(client, "салом", "Ассалому алайкум!").status_code == 400  # last turn must be the user's
    assert post(client, "x" * 4001).status_code == 400


def run_llm(monkeypatch, out: ChatLLMOut, texts=("салом",)):
    calls = {}

    async def fake(contents, schema, **kw):
        calls["contents"], calls["kw"] = contents, kw
        return out

    monkeypatch.setattr(chat.llm, "generate_json", fake)
    monkeypatch.setattr(type(chat.llm), "available", property(lambda self: True))
    msgs = [ChatTurn(role="user" if i % 2 == 0 else "bot", text=x) for i, x in enumerate(texts)]
    return asyncio.run(chat.reply(msgs, "tg")), calls


def test_llm_reply_masks_numbers_and_maps_roles(monkeypatch):
    out = ChatLLMOut(intent="chat", reply="Занг занед ба +992 93 111 22 33", reply_lang="tg")
    res, calls = run_llm(monkeypatch, out, texts=("салом", "Ваалейкум ассалом!", "рақам диҳед"))
    assert "+992" not in res.reply and res.fallback is False
    assert [c["role"] for c in calls["contents"]] == ["user", "model", "user"]
    system = calls["kw"]["system"]
    assert "{countries}" not in system and "{lang_name}" not in system and "Россия" in system


def test_llm_check_keeps_user_text_when_extraction_is_too_short(monkeypatch):
    text = "ака дар Маскав кор ҳаст, пешпардохт 3000 сомонӣ ба корт"
    res, _ = run_llm(monkeypatch, ChatLLMOut(intent="check", reply="Хуб", reply_lang="tg", ad_text="кор"), (text,))
    assert res.intent == "check" and res.ad_text == text


def test_llm_failure_falls_back_to_rules(monkeypatch):
    async def boom(*a, **kw):
        raise chat.LLMError("quota")

    monkeypatch.setattr(chat.llm, "generate_json", boom)
    monkeypatch.setattr(type(chat.llm), "available", property(lambda self: True))
    res = asyncio.run(chat.reply([ChatTurn(role="user", text="салом")], "tg"))
    assert res.fallback is True and res.reply == chat.TEMPLATES["greet"]["tg"]
