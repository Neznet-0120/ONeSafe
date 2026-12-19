"""ONeSafe Telegram bot: forward a job offer (text, screenshot, voice) → verdict in plain words.

Runs as its own process next to the API (python -m bot) and only talks to it over HTTP,
so the bot can never break the web app. Long polling: no public URL needed.
Privacy: no message text is logged; users are known to the API only by an HMAC of their
Telegram id; the language choice is stored under the same HMAC.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import re
from pathlib import Path

from bot import format as fmt
from bot.clients import ApiError, OneSafeApi, Telegram, TelegramError
from bot.texts import DEFAULT_LANG, LANGS, button_action, t

log = logging.getLogger("onesafe.bot")

MAX_IMAGE = 5 * 1024 * 1024
MAX_AUDIO = 10 * 1024 * 1024
# A message that is only a phone / card / @name / link → "check before paying" instead of a full check.
IDENT_RE = re.compile(r"[\d\s+()\-]{9,25}|@[A-Za-z][A-Za-z0-9_]{3,31}|(https?://)?t\.me/[A-Za-z0-9_/]+")


def looks_like_identifier(text: str) -> bool:
    if not IDENT_RE.fullmatch(text):
        return False
    if text.startswith("@") or "t.me/" in text:
        return True
    return sum(c.isdigit() for c in text) >= 9   # phone or card
ERROR_KEYS = {429: "rate_limited", 413: "too_large", 0: "unavailable", 502: "unavailable", 504: "unavailable"}


class LangStore:
    """user hash → language, kept in a small JSON file."""

    def __init__(self, path: Path | None) -> None:
        self.path = path
        self.data: dict[str, str] = {}
        if path and path.exists():
            try:
                self.data = json.loads(path.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                log.warning("Could not read %s, starting empty", path)

    def get(self, uid: str) -> str | None:
        return self.data.get(uid)

    def set(self, uid: str, lang: str) -> None:
        self.data[uid] = lang
        if self.path:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data), encoding="utf-8")
            tmp.replace(self.path)


class OneSafeBot:
    def __init__(self, tg: Telegram, api: OneSafeApi, *, salt: str, state_path: Path | None = None) -> None:
        self.tg = tg
        self.api = api
        self.salt = salt.encode()
        self.langs = LangStore(state_path)
        self.waiting_number: set[str] = set()   # users who pressed "Check a number"
        self.offset = 0

    # ------------------------------------------------------------ helpers
    def uid(self, user_id: int) -> str:
        return "tg-" + hmac.new(self.salt, f"tg:{user_id}".encode(), hashlib.sha256).hexdigest()[:32]

    def lang_of(self, uid: str, tg_lang: str | None) -> str:
        if saved := self.langs.get(uid):
            return saved
        code = (tg_lang or "")[:2]
        return code if code in ("ru",) else DEFAULT_LANG   # Telegram in Russian → ru, else Tajik

    async def _error(self, chat_id: int, lang: str, exc: ApiError, *, voice: bool = False) -> None:
        if voice and exc.status in (400, 503):
            key = "voice_unavailable"
        elif exc.status == 400:
            key = "unsupported"
        else:
            key = ERROR_KEYS.get(exc.status, "unavailable")
        log.info("API error %s %s", exc.status, exc.code)
        await self.tg.send(chat_id, t(key, lang))

    async def _typing(self, chat_id: int) -> None:
        try:
            await self.tg.call("sendChatAction", chat_id=chat_id, action="typing")
        except TelegramError:
            pass

    # ------------------------------------------------------------ dispatch
    async def handle(self, update: dict) -> None:
        try:
            if "callback_query" in update:
                await self.on_callback(update["callback_query"])
            elif "message" in update:
                await self.on_message(update["message"])
        except TelegramError as exc:
            log.warning("Telegram error: %s", exc)
        except Exception:  # one bad update must never stop the bot
            log.exception("Failed to handle update")

    async def on_message(self, msg: dict) -> None:
        chat = msg.get("chat") or {}
        if chat.get("type") != "private" or "from" not in msg:
            return  # groups: stay silent
        chat_id = chat["id"]
        uid = self.uid(msg["from"]["id"])
        lang = self.lang_of(uid, msg["from"].get("language_code"))
        text = (msg.get("text") or msg.get("caption") or "").strip()
        log.info("message kind=%s", next((k for k in ("photo", "voice", "audio", "document", "text") if k in msg),
                                        "other"))

        if text.startswith("/"):
            cmd = text.split()[0].split("@")[0].lower()
            if cmd in ("/start", "/help"):
                await self.tg.send(chat_id, t("welcome", lang), fmt.main_menu(lang))
                if cmd == "/start" and not self.langs.get(uid):
                    await self.tg.send(chat_id, t("choose_lang", lang), fmt.lang_keyboard())
                return
            if cmd == "/lang":
                await self.tg.send(chat_id, t("choose_lang", lang), fmt.lang_keyboard())
                return

        if "photo" in msg or (msg.get("document") or {}).get("mime_type", "").startswith("image/"):
            return await self.check_photo(chat_id, uid, lang, msg, text)
        if "voice" in msg or "audio" in msg:
            return await self.check_voice(chat_id, uid, lang, msg)
        if not text:
            return await self.tg.send(chat_id, t("unsupported", lang), fmt.main_menu(lang))

        action = button_action(text)
        if action == "btn_check":
            self.waiting_number.discard(uid)
            return await self.tg.send(chat_id, t("send_ad", lang))
        if action == "btn_number":
            self.waiting_number.add(uid)
            return await self.tg.send(chat_id, t("number_prompt", lang))
        if action == "btn_help":
            return await self.tg.send(chat_id, t("help_general", lang))
        if action == "btn_lang":
            return await self.tg.send(chat_id, t("choose_lang", lang), fmt.lang_keyboard())

        if uid in self.waiting_number or looks_like_identifier(text):
            asked = uid in self.waiting_number
            self.waiting_number.discard(uid)
            if await self.check_identifier(chat_id, uid, lang, text, quiet=not asked):
                return
            if asked:
                return
        await self.check_text(chat_id, uid, lang, text)

    # ------------------------------------------------------------ actions
    async def check_text(self, chat_id: int, uid: str, lang: str, text: str) -> None:
        await self._typing(chat_id)
        try:
            res = await self.api.check(uid, lang, text=text)
        except ApiError as exc:
            return await self._error(chat_id, lang, exc)
        body, markup = fmt.check_message(res, lang)
        await self.tg.send(chat_id, body, markup)

    async def check_photo(self, chat_id: int, uid: str, lang: str, msg: dict, caption: str) -> None:
        if "photo" in msg:
            sizes = [p for p in msg["photo"] if (p.get("file_size") or 0) <= MAX_IMAGE] or msg["photo"][:1]
            file_id = sizes[-1]["file_id"]
        else:
            file_id = msg["document"]["file_id"]
        await self._typing(chat_id)
        data = await self.tg.download(file_id, MAX_IMAGE)
        if data is None:
            return await self.tg.send(chat_id, t("too_large", lang))
        try:
            res = await self.api.check(uid, lang, text=caption or None, image=(data, "image/jpeg"))
        except ApiError as exc:
            return await self._error(chat_id, lang, exc)
        body, markup = fmt.check_message(res, lang)
        await self.tg.send(chat_id, body, markup)

    async def check_voice(self, chat_id: int, uid: str, lang: str, msg: dict) -> None:
        media = msg.get("voice") or msg.get("audio")
        await self._typing(chat_id)
        data = await self.tg.download(media["file_id"], MAX_AUDIO)
        if data is None:
            return await self.tg.send(chat_id, t("too_large", lang))
        try:
            res = await self.api.voice(uid, lang, data, media.get("mime_type") or "audio/ogg")
        except ApiError as exc:
            return await self._error(chat_id, lang, exc, voice=True)
        body, markup = fmt.check_message(res, lang, transcript=res.get("extracted_text"))
        await self.tg.send(chat_id, body, markup)

    async def check_identifier(self, chat_id: int, uid: str, lang: str, value: str, *, quiet: bool) -> bool:
        """True if answered. quiet: not an identifier → say nothing (caller runs a full check)."""
        try:
            info = await self.api.identifier(uid, lang, value)
        except ApiError as exc:
            if exc.status == 400:
                if not quiet:
                    await self.tg.send(chat_id, t("not_identifier", lang))
                return False
            await self._error(chat_id, lang, exc)
            return True
        await self.tg.send(chat_id, fmt.identifier_message(info, lang))
        return True

    # ------------------------------------------------------------ buttons
    async def on_callback(self, cb: dict) -> None:
        data = cb.get("data") or ""
        msg = cb.get("message") or {}
        chat_id = (msg.get("chat") or {}).get("id")
        uid = self.uid(cb["from"]["id"])
        lang = self.lang_of(uid, cb["from"].get("language_code"))
        try:
            await self.tg.call("answerCallbackQuery", callback_query_id=cb["id"])
        except TelegramError:
            pass
        if chat_id is None:
            return
        kind, _, rest = data.partition(":")

        if kind == "l" and rest in LANGS:
            self.langs.set(uid, rest)
            await self.tg.send(chat_id, t("lang_set", rest), fmt.main_menu(rest))
            await self.tg.send(chat_id, t("send_ad", rest))
            return

        if kind in ("q", "r", "h", "rc"):
            check_id, _, channel = rest.partition(":")
            if not check_id.isdigit():
                return
            try:
                check = await self.api.get_check(uid, int(check_id))
            except ApiError as exc:
                return await self._error(chat_id, lang, exc)

            if kind == "q":
                for part in fmt.questions_message(check, lang):
                    await self.tg.send(chat_id, part)
            elif kind == "r":
                await self.tg.send(chat_id, t("report_channel", lang), fmt.channel_keyboard(check["check_id"], lang))
            elif kind == "rc":
                try:
                    res = await self.api.report(uid, lang, check, channel or "other")
                except ApiError as exc:
                    return await self._error(chat_id, lang, exc)
                try:  # remove the channel buttons so the report is not sent twice
                    await self.tg.call("editMessageReplyMarkup", chat_id=chat_id, message_id=msg.get("message_id"),
                                       reply_markup={"inline_keyboard": []})
                except TelegramError:
                    pass
                await self.tg.send(chat_id, f"✅ {res.get('message', '')}\n{t('report_done', lang)}")
            elif kind == "h":
                await self.send_help(chat_id, uid, lang, check.get("country"))

    async def send_help(self, chat_id: int, uid: str, lang: str, country: str | None) -> None:
        if country:
            try:
                c = await self.api.country(uid, lang, country)
                return await self.tg.send(chat_id, fmt.country_help_message(c, lang))
            except ApiError:
                pass  # country without a card → general help
        await self.tg.send(chat_id, t("help_general", lang))

    # ------------------------------------------------------------ polling
    async def setup(self) -> dict:
        me = await self.tg.call("getMe")
        await self.tg.call("deleteWebhook", drop_pending_updates=False)
        for lang_code, lang in (("", "tg"), ("ru", "ru"), ("en", "en")):
            cmds = [{"command": "start", "description": {"tg": "Оғоз", "ru": "Начать", "en": "Start"}[lang]},
                    {"command": "lang", "description": {"tg": "Забон", "ru": "Язык", "en": "Language"}[lang]}]
            try:
                await self.tg.call("setMyCommands", commands=cmds, language_code=lang_code or None)
            except TelegramError:
                pass
        return me

    async def poll_once(self, timeout: int = 30) -> list[dict]:
        updates = await self.tg.call("getUpdates", offset=self.offset or None, timeout=timeout,
                                     allowed_updates=["message", "callback_query"])
        if updates:
            self.offset = updates[-1]["update_id"] + 1
        return updates

    async def run(self, concurrency: int = 8) -> None:
        sem = asyncio.Semaphore(concurrency)
        tasks: set[asyncio.Task] = set()

        async def worker(u: dict) -> None:
            async with sem:
                await self.handle(u)

        backoff = 1.0
        while True:
            try:
                updates = await self.poll_once()
                backoff = 1.0
            except TelegramError as exc:
                if exc.code == 401:
                    raise
                wait = exc.retry_after or backoff
                log.warning("getUpdates failed (%s); retry in %.0fs", exc, wait)
                await asyncio.sleep(wait)
                backoff = min(backoff * 2, 30)
                continue
            except Exception as exc:  # network down: keep trying
                log.warning("getUpdates failed (%s); retry in %.0fs", type(exc).__name__, backoff)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30)
                continue
            for u in updates:
                task = asyncio.create_task(worker(u))
                tasks.add(task)
                task.add_done_callback(tasks.discard)
