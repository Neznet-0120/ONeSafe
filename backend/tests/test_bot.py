"""Telegram bot: fake Telegram API (httpx.MockTransport) + the real backend app behind the bot's HTTP client."""

import asyncio
import itertools
import json

import httpx
import pytest

from app.config import settings
from app.services.chat import TEMPLATES
from bot import format as fmt
from bot.app import OneSafeBot
from bot.clients import OneSafeApi, Telegram
from bot.texts import t

TOKEN = "123:TEST"
SCAM = (
    "Работа в Москве, склад, 150 000 руб. Оформление 3000 сомони на карту, договор на месте. "
    "Срочно, мест мало! Звоните {phone}"
)
JPEG = b"\xff\xd8\xff\xe0" + bytes(200)
OGG = b"OggS" + bytes(200)
_ids = itertools.count(1)
CHECKING = {t(k, lang) for k in ("checking", "web_checking") for lang in ("tg", "ru", "en")}


class FakeTelegram:
    def __init__(self, files=None):
        self.calls: list[tuple[str, dict]] = []
        self.files = files or {}

    async def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.startswith(f"/file/bot{TOKEN}/"):
            return httpx.Response(200, content=self.files[path.rsplit("/", 1)[-1]])
        method = path.rsplit("/", 1)[-1]
        body = json.loads(await request.aread() or b"{}")
        self.calls.append((method, body))
        result = {
            "getMe": {"id": 1, "username": "onesafe_test_bot"},
            "sendMessage": {"message_id": next(_ids)},
            "getFile": {
                "file_id": body.get("file_id"),
                "file_path": f"f/{body.get('file_id')}",
                "file_size": len(self.files.get(body.get("file_id"), b"")),
            },
            "getUpdates": [],
        }.get(method, True)
        return httpx.Response(200, json={"ok": True, "result": result})

    def sent(self, method=None):
        """Final messages the user sees: sent or edited-in, without the "⏳ checking…" placeholders."""
        if method:
            return [b for m, b in self.calls if m == method]
        return [b for m, b in self.calls if m in ("sendMessage", "editMessageText") and b["text"] not in CHECKING]

    def texts(self):
        return [b["text"] for b in self.sent()]


def backend_transport(client):
    """Route the bot's API calls into the FastAPI TestClient (real app, test DB, no LLM)."""

    async def handler(request: httpx.Request) -> httpx.Response:
        body = await request.aread()
        url = request.url.path + (f"?{request.url.query.decode()}" if request.url.query else "")
        headers = {k: v for k, v in request.headers.items() if k.lower() not in ("host", "content-length")}
        r = client.request(request.method, url, content=body, headers=headers)
        return httpx.Response(r.status_code, content=r.content, headers={"content-type": r.headers["content-type"]})

    return httpx.MockTransport(handler)


def make_bot(client, tmp_path=None, files=None, api_transport=None):
    fake = FakeTelegram(files)
    tg = Telegram(TOKEN, transport=httpx.MockTransport(fake.handler))
    api = OneSafeApi("http://api", settings.BOT_API_KEY, transport=api_transport or backend_transport(client))
    bot = OneSafeBot(tg, api, salt=settings.HASH_SALT, state_path=(tmp_path / "state.json") if tmp_path else None)
    return bot, fake


def msg(user=1, text=None, lang_code=None, chat_type="private", **extra):
    m = {
        "message_id": next(_ids),
        "chat": {"id": user, "type": chat_type},
        "from": {"id": user, "language_code": lang_code},
        **extra,
    }
    if text is not None:
        m["text"] = text
    return {"update_id": next(_ids), "message": m}


def cb(data, user=1, message_id=99):
    return {
        "update_id": next(_ids),
        "callback_query": {
            "id": str(next(_ids)),
            "data": data,
            "from": {"id": user},
            "message": {"message_id": message_id, "chat": {"id": user, "type": "private"}},
        },
    }


def run(bot, *updates):
    async def go():
        for u in updates:
            await bot.handle(u)

    asyncio.run(go())


def buttons(body):
    return [b["callback_data"] for row in body["reply_markup"]["inline_keyboard"] for b in row]


# ---------------------------------------------------------------- tests


def test_start_language_and_persistence(client, tmp_path):
    bot, fake = make_bot(client, tmp_path)
    run(bot, msg(user=11, text="/start"))
    welcome, choose = fake.sent()
    assert welcome["text"] == t("welcome", "tg")  # Tajik by default
    assert welcome["reply_markup"]["keyboard"][0][0]["text"] == t("btn_check", "tg")
    assert buttons(choose) == ["l:tg", "l:ru", "l:en"]

    run(bot, cb("l:ru", user=11))
    assert t("lang_set", "ru") in fake.texts()
    bot2, fake2 = make_bot(client, tmp_path)  # restart keeps the choice
    run(bot2, msg(user=11, text="/help"))
    assert fake2.texts()[0] == t("welcome", "ru")


def test_russian_telegram_defaults_to_russian(client):
    bot, fake = make_bot(client)
    run(bot, msg(user=12, text="/help", lang_code="ru"))
    assert fake.texts()[0] == t("welcome", "ru")


def test_text_check_verdict_first_with_buttons(client):
    bot, fake = make_bot(client)
    run(bot, msg(user=13, text=SCAM.format(phone="+992 93 555 66 70")))
    assert fake.sent("sendChatAction")  # "typing…" while checking
    body = fake.sent()[-1]
    assert body["text"].startswith("🔴")
    assert t("todo", "tg") in body["text"] and t("offline_note", "tg") in body["text"]
    assert body["text"].count("\n• ") <= 3  # at most 3 reasons
    data = buttons(body)
    assert [d.split(":")[0] for d in data] == ["q", "r", "h"]


def test_questions_report_and_help_flow(client):
    phone = "+992 93 555 66 71"
    bot, fake = make_bot(client)
    run(bot, msg(user=14, text=SCAM.format(phone=phone)))
    check_id = buttons(fake.sent()[-1])[0].split(":")[1]

    run(bot, cb(f"q:{check_id}", user=14))
    questions, reply = fake.texts()[-2:]
    assert questions.startswith(t("questions", "tg")) and "<code>" in reply

    run(bot, cb(f"r:{check_id}", user=14))
    assert f"rc:{check_id}:whatsapp" in buttons(fake.sent()[-1])
    run(bot, cb(f"rc:{check_id}:whatsapp", user=14))
    assert fake.sent("editMessageReplyMarkup")  # buttons removed: no double report
    assert fake.texts()[-1].startswith("✅") and t("report_done", "tg") in fake.texts()[-1]
    assert client.get("/api/identifier", params={"value": phone}).json()["reports_count"] == 1

    run(bot, cb(f"h:{check_id}", user=14))
    assert "🆘" in fake.texts()[-1] and "Русия" in fake.texts()[-1]  # country card for RU


def test_bot_users_count_as_separate_reporters(client):
    phone = "+992 93 555 66 72"
    for user in (21, 22, 23):
        bot, fake = make_bot(client)
        run(bot, msg(user=user, text=SCAM.format(phone=phone)))
        check_id = buttons(fake.sent()[-1])[0].split(":")[1]
        run(bot, cb(f"rc:{check_id}:telegram", user=user))
    # All three came from the same host, yet count as 3 people → high.
    bot, fake = make_bot(client)
    run(bot, msg(user=24, text=phone))
    assert fake.texts()[-1].startswith("🔴") and "3" in fake.texts()[-1]


def test_wrong_bot_key_is_ignored(client):
    phone = "+992 93 555 66 73"
    for cid in ("tg-aaaaaaaaaaaa", "tg-bbbbbbbbbbbb"):
        client.post(
            "/api/reports",
            json={"scheme_type": "prepayment", "channel": "sms", "phone": phone},
            headers={"X-Bot-Key": "wrong", "X-Client-Id": cid, "X-Forwarded-For": "10.7.7.7"},
        )
    assert client.get("/api/identifier", params={"value": phone}).json()["reports_count"] == 1


def test_number_button_flow(client):
    bot, fake = make_bot(client)
    run(bot, msg(user=15, text=t("btn_number", "tg")))
    assert fake.texts()[-1] == t("number_prompt", "tg")
    run(bot, msg(user=15, text="салом"))
    assert fake.texts()[-1] == t("not_identifier", "tg")
    run(bot, msg(user=15, text="@clean_name_123"))
    info, question = fake.texts()[-2:]
    assert info.startswith("⚪") and "не значит" not in info  # tg by default
    assert question == t("pay_question", "tg") and buttons(fake.sent()[-1]) == ["pq:y", "pq:n"]


def test_new_number_is_never_called_safe_and_the_question_decides(client):
    bot, fake = make_bot(client)
    run(bot, msg(user=16, text="/start", lang_code="ru"))
    run(bot, cb("l:ru", user=16))
    run(bot, msg(user=16, text="+992 93 800 00 01"))
    info, question = fake.texts()[-2:]
    assert info.startswith("⚪") and "не значит" in info and "безопасно" in info
    assert question == t("pay_question", "ru")

    run(bot, cb("pq:y", user=16))
    assert fake.sent("editMessageReplyMarkup")  # buttons removed: one answer
    verdict = fake.texts()[-1]
    assert verdict.startswith("🔴") and "личную карту" in verdict

    run(bot, msg(user=16, text="+992 93 800 00 02"))
    run(bot, cb("pq:n", user=16))
    verdict, tip = fake.texts()[-2:]
    assert not verdict.startswith("🔴") and tip == t("pay_ad_tip", "ru")


def test_pay_question_after_restart_asks_for_the_number_again(client):
    bot, fake = make_bot(client)
    run(bot, cb("pq:y", user=17))
    assert fake.texts()[-1] == t("pay_expired", "tg")


def test_reported_number_gets_no_question(client):
    phone = "+992 93 800 00 03"
    for n in range(3):
        client.post(
            "/api/reports",
            json={"scheme_type": "prepayment", "channel": "sms", "phone": phone},
            headers={"X-Device-Id": f"dev-botq-{n:04d}"},
        )
    bot, fake = make_bot(client)
    run(bot, msg(user=18, text=phone))
    assert fake.texts()[-1].startswith("🔴") and not fake.sent()[-1].get("reply_markup")


def test_photo_without_ai_says_unreadable(client):
    """No LLM → the rules cannot read a picture: say so, don't ask to "send a photo" again."""
    bot, fake = make_bot(client, files={"big": JPEG})
    run(bot, msg(user=16, photo=[{"file_id": "big", "file_size": len(JPEG)}]))
    assert fake.sent("getFile")
    assert fake.sent("sendMessage")[0]["text"] == t("checking", "tg")  # instant feedback
    assert fake.sent("editMessageText")[0]["text"] == t("photo_unreadable", "tg")


def test_photo_with_ai_is_checked(client, monkeypatch):
    from app.schemas import Analysis
    from app.services import analyzer

    seen = {}

    async def fake_llm(text, lang, chunks, image, mime):
        seen["image"] = image
        return Analysis(
            risk_level="high",
            summary="Ин қаллобӣ аст.",
            red_flags=[],
            questions=["a", "b", "c"],
            suggested_reply="r",
            extracted_text="Кор дар Маскав. Пешпардохт 3000 сомонӣ ба корт.",
        )

    monkeypatch.setattr(analyzer, "llm_analyze", fake_llm)
    bot, fake = make_bot(client, files={"p": JPEG})
    run(bot, msg(user=26, photo=[{"file_id": "p", "file_size": len(JPEG)}]))
    assert seen["image"] == JPEG
    final = fake.sent("editMessageText")[0]
    assert final["text"].startswith("🔴") and buttons(final)


def test_text_reply_to_photo_checks_the_photo(client, monkeypatch):
    from app.schemas import Analysis
    from app.services import analyzer

    async def fake_llm(text, lang, chunks, image, mime):
        assert image == JPEG and "ответь" not in text
        return Analysis(
            risk_level="medium",
            summary="Эҳтиёт.",
            red_flags=[],
            questions=["a", "b", "c"],
            suggested_reply="r",
            extracted_text="Кор дар Маскав, музд баланд, тамос дар WhatsApp",
        )

    monkeypatch.setattr(analyzer, "llm_analyze", fake_llm)
    bot, fake = make_bot(client, files={"p": JPEG})
    photo_msg = {
        "message_id": 5,
        "chat": {"id": 27, "type": "private"},
        "from": {"id": 27},
        "photo": [{"file_id": "p", "file_size": len(JPEG)}],
    }
    run(bot, msg(user=27, text="ответь на это фото пожалуйста", reply_to_message=photo_msg))
    assert fake.texts()[-1].startswith("🟡")


def test_voice_without_llm_is_friendly(client):
    bot, fake = make_bot(client, files={"v": OGG})
    run(bot, msg(user=17, voice={"file_id": "v", "mime_type": "audio/ogg", "file_size": len(OGG)}))
    assert fake.texts()[-1] == t("voice_unavailable", "tg")


def test_backend_down_and_rate_limit(client):
    def down(request):
        raise httpx.ConnectError("refused")

    bot, fake = make_bot(client, api_transport=httpx.MockTransport(down))
    run(bot, msg(user=18, text=SCAM.format(phone="")))
    assert fake.texts()[-1] == t("unavailable", "tg")

    limited = httpx.MockTransport(
        lambda r: httpx.Response(429, json={"error": {"code": "rate_limited", "message": "x"}})
    )
    bot, fake = make_bot(client, api_transport=limited)
    run(bot, msg(user=18, text=SCAM.format(phone="")))
    assert fake.texts()[-1] == t("rate_limited", "tg")


def test_groups_and_stickers(client):
    bot, fake = make_bot(client)
    run(bot, msg(user=-100, text=SCAM.format(phone=""), chat_type="group"))
    assert not fake.sent()
    run(bot, msg(user=19, sticker={"file_id": "s"}))
    assert fake.texts()[-1] == t("unsupported", "tg")


def test_html_is_escaped():
    res = {
        "check_id": 1,
        "risk_level": "medium",
        "summary": "<b>x</b> & y",
        "matches": {},
        "red_flags": [{"title": "<script>"}],
        "fallback": False,
    }
    body, _ = fmt.check_message(res, "ru")
    assert "&lt;b&gt;x&lt;/b&gt; &amp; y" in body and "&lt;script&gt;" in body


@pytest.mark.parametrize(
    "text,expected",
    [("+992 90 123 45 67", True), ("8600 1234 5678 1234", True), ("@agent_x", True), ("Hello", False), ("2024", False)],
)
def test_identifier_detection(text, expected):
    from bot.app import looks_like_identifier

    assert looks_like_identifier(text) is expected


def test_telegram_send_retries_on_connect_error(client):
    fake = FakeTelegram()
    fails = {"n": 2}

    async def flaky(request):
        if request.url.path.endswith("/sendMessage") and fails["n"]:
            fails["n"] -= 1
            raise httpx.ConnectTimeout("tls handshake timed out")
        return await fake.handler(request)

    tg = Telegram(TOKEN, transport=httpx.MockTransport(flaky))
    bot = OneSafeBot(
        tg, OneSafeApi("http://api", settings.BOT_API_KEY, transport=backend_transport(client)), salt=settings.HASH_SALT
    )
    import bot.clients as clients

    orig = clients.asyncio.sleep
    clients.asyncio.sleep = lambda s: orig(0)
    try:
        run(bot, msg(user=31, text="/help"))
    finally:
        clients.asyncio.sleep = orig
    assert fake.texts()[0] == t("welcome", "tg")  # delivered on the 3rd attempt, once
    assert len(fake.sent()) == 1


# ---------------------------------------------------------------- conversation


def chat_transport(client, replies):
    """Real backend, except /api/chat answers from `replies` and records what the bot sent."""
    inner = backend_transport(client)
    seen = []

    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/chat":
            seen.append(json.loads(await request.aread()))
            return httpx.Response(200, json=replies.pop(0))
        return await inner.handle_async_request(request)

    return httpx.MockTransport(handler), seen


def test_small_talk_gets_a_reply_without_a_check(client):
    bot, fake = make_bot(client)
    run(bot, msg(user=40, text="салом брат чи хел"))
    assert fake.texts() == [TEMPLATES["greet"]["tg"]]
    assert not any(b["text"] in CHECKING for _, b in fake.calls if _ == "sendMessage")


def test_conversation_history_and_check_intent(client):
    ad = "Дар Маскав склад, 150 000 рубл, барои оформление 3000 сомонӣ ба корт, шартнома дар ҷой"
    replies = [
        {"intent": "chat", "reply": "Ваалейкум ассалом! <Хуш> омадед.", "reply_lang": "tg", "ad_text": None},
        {"intent": "check", "reply": "Хуб, месанҷам.", "reply_lang": "tg", "ad_text": ad},
        {"intent": "chat", "reply": "Чунки пешпардохт ба корти шахсӣ мепурсанд.", "reply_lang": "tg"},
    ]
    transport, seen = chat_transport(client, replies)
    bot, fake = make_bot(client, api_transport=transport)
    run(bot, msg(user=41, text="ассалом"))
    assert fake.texts()[-1] == "Ваалейкум ассалом! &lt;Хуш&gt; омадед."  # model text is escaped

    run(bot, msg(user=41, text="ака як нафар кор пешниҳод кард: " + ad))
    assert fake.texts()[-1].startswith("🔴")  # the check verdict, not the chat reply

    run(bot, msg(user=41, text="чаро хатарнок?"))
    roles = [m["role"] for m in seen[-1]["messages"]]
    assert roles == ["user", "bot", "user", "bot", "user"]
    assert seen[-1]["messages"][3]["text"].startswith("[Проверка ONeSafe: риск high")
    assert fake.texts()[-1] == "Чунки пешпардохт ба корти шахсӣ мепурсанд."


def test_long_text_and_check_button_skip_the_chat(client):
    transport, seen = chat_transport(client, [])
    bot, fake = make_bot(client, api_transport=transport)
    long_ad = SCAM.format(phone="") + " Подробности в личке. " * 10
    run(bot, msg(user=42, text=long_ad))
    run(bot, msg(user=42, text=t("btn_check", "tg")), msg(user=42, text="кор дар Маскав"))
    assert not seen  # neither went through /api/chat
    assert fake.texts()[-1] != t("send_ad", "tg")


def test_chat_endpoint_down_falls_back_to_check(client):
    inner = backend_transport(client)

    async def handler(request):
        if request.url.path == "/api/chat":
            return httpx.Response(503, json={"error": {"code": "unavailable", "message": "x"}})
        return await inner.handle_async_request(request)

    bot, fake = make_bot(client, api_transport=httpx.MockTransport(handler))
    run(bot, msg(user=43, text="кор ҳаст?"))
    assert fake.texts()[-1]  # answered with a check result instead of silence
    assert fake.texts()[-1] != t("unavailable", "tg")


def test_not_job_message():
    res = {"check_id": 5, "risk_level": "unknown", "topic": "not_job", "summary": "Это аренда <квартиры>."}
    text, markup = fmt.check_message(res, "ru")
    assert text.startswith(t("head_not_job", "ru")) and "&lt;квартиры&gt;" in text
    assert t("not_job_tips", "ru") in text and markup is None
    assert t("head_unknown", "ru") not in text


def test_web_followup_after_verdict(client, monkeypatch):
    from app.schemas import WebFinding, WebSource
    from app.services import webcheck

    async def fake_build(check_id, lang, text, risk, topic):
        src = [WebSource(title="forum.example", url="https://forum.example/t/1")]
        f = WebFinding(kind="web", level="high", text="Жалобы на этот <номер>", sources=src)
        return webcheck.WebCheck(
            check_id=check_id,
            created_at="x",
            status="done",
            risk_level="high",
            raised=risk != "high",
            summary="Найдены тревожные сведения.",
            findings=[f],
            searched=["+992 ••• 66 72"],
            platforms=[
                webcheck.WebPlatform(platform="web", name="другие сайты", found=1),
                webcheck.WebPlatform(platform="instagram", name="Instagram", found=0),
            ],
            conclusion="Есть жалобы на этот номер.",
            advice="Не платите.",
            suggested_reply="Пришлите <договор>.",
        )

    monkeypatch.setattr(webcheck, "build", fake_build)
    bot, fake = make_bot(client)
    run(bot, msg(user=44, text=SCAM.format(phone="+992 93 555 66 72")))
    texts = fake.texts()
    assert texts[-2].startswith("🔴")  # the verdict first
    web = texts[-1]
    assert web.startswith(t("web_title", "tg")) and "&lt;номер&gt;" in web
    assert '<a href="https://forum.example/t/1">forum.example</a>' in web
    assert "<b>Есть жалобы на этот номер.</b>" in web and "другие сайты — 1, Instagram" in web
    assert "<code>Пришлите &lt;договор&gt;.</code>" in web and "Не платите." in web
    assert bot.history[bot.uid(44)][0][-1]["text"].startswith("[Проверка в интернете")


def test_web_followup_hidden_when_nothing_found(client):
    bot, fake = make_bot(client)  # tests: no LLM → search unavailable, no sites or @names → nothing to show
    run(bot, msg(user=45, text=SCAM.format(phone="+992 93 555 66 73")))
    assert fake.texts()[-1].startswith("🔴")
    assert any(m == "deleteMessage" for m, _ in fake.calls)
