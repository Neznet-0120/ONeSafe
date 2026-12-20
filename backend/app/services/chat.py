"""Bot conversation: understand street Tajik / Latin / Russian mix, answer politely, spot job offers.

Nothing about the conversation is stored: the bot sends the last few turns with each request.
Without the LLM a small rule set keeps the bot useful: job offers still go to the check,
greetings and thanks get a polite answer, everything else gets a hint what to send.
"""

from __future__ import annotations

import logging
import re
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel

from app.config import settings
from app.schemas import ChatOut, ChatTurn
from app.services import texts
from app.services.countries import agreement_countries_text
from app.services.extractor import CARD_RE, PHONE_RE
from app.services.llm import LLMError, llm

log = logging.getLogger("onesafe.chat")

MAX_REPLY = 600
MAX_TURN_CHARS = 2000
RX = re.IGNORECASE | re.UNICODE


class ChatLLMOut(BaseModel):
    intent: Literal["chat", "check"]
    reply: str
    reply_lang: Literal["tg", "ru", "en"] = "tg"
    ad_text: str | None = None


@lru_cache(maxsize=1)
def _system_template() -> str:
    return (settings.PROMPTS_DIR / "chat.txt").read_text(encoding="utf-8")


def _system(lang: str) -> str:
    return (
        _system_template()
        .replace("{lang_name}", texts.LANG_NAMES[lang])
        .replace("{countries}", agreement_countries_text())
    )


def _mask_numbers(text: str) -> str:
    """The model must not invent phone numbers or cards; strip any that slip through."""
    text = CARD_RE.sub("[•••]", text)
    return PHONE_RE.sub("[•••]", text)


# ---------------------------------------------------------------- rules (no LLM)

TG_LETTERS = re.compile(r"[ҳқҷғӯӣҲҚҶҒӮӢ]")
TG_WORDS = re.compile(
    r"\b(?:салом|ассалом\w*|чи\s*хел|чихел|раҳмат|рахмат|ташаккур|кор|ҳаст|хаст|аст|нест|мекунам|мекунад|"
    r"мепурса[нд]|медиҳ\w*|мефирист\w*|бародар|ака|апа|ҷон|чон|дар|барои|пул|маош|корт|шумо|ман|"
    r"salom|assalom\w*|chi\s*xel|chixel|rahmat|tashakkur|kor|hast|ast|nest|mekunam|barodar|aka|dar|baroi|pul|maosh|"
    r"shumo|man|chi\s*tavr|kujo|mepursan|mefiristam|medihad)\b",
    RX,
)
EN_WORDS = re.compile(r"\b(?:hello|hi|hey|thanks|thank you|please|job|work|salary|check|what|how|is it|scam)\b", RX)
CYRILLIC = re.compile(r"[а-яё]", RX)

GREETING = re.compile(
    r"^\W*(?:салом|ассалому?\s*ал[аеи]йкум|ассалом|салам|привет|здравствуй\w*|добр\w+\s+(?:день|утро|вечер)|"
    r"salom|assalomu?\s*alaykum|salam|privet|hello|hi|hey)\b",
    RX,
)
THANKS = re.compile(r"\b(?:раҳмат|рахмат|ташаккур|спасибо|спс|благодар\w*|rahmat|tashakkur|thanks|thank you|thx)\b", RX)
ASK_CHECK = re.compile(r"\b(?:провер\w*|санҷ\w*|санҷед|sanj\w*|tekshir\w*|check|verify|ростай|рост аст|rost ast)\b", RX)
JOB = re.compile(
    r"ваканс\w*|работ\w*|рабоч\w*|зарплат\w*|оклад|склад|стройк\w*|кор(?:и|ҳо|ро)?\b|корёб\w*|маош|музд|"
    r"\b(?:rabot\w*|vakans\w*|kor|maosh|job|work|salary|vacanc\w*|hiring)\b",
    RX,
)
CONDITION = re.compile(
    r"\d|предоплат\w*|оплат\w*|перев[ео]д\w*|карт\w*|корт|виз[аыу]|паспорт|шиноснома|договор|шартнома|билет|"
    r"росси\w*|русия|москв\w*|маскав|корея|корё|дуба[йи]|оаэ|амороти|турци\w*|туркия|казахстан|қазоқистон|польш\w*|"
    r"сомон\w*|рубл\w*|доллар\w*|\$|€|pul|karta|viza|dollar|rubl|visa|card|prepay\w*|transfer|passport",
    RX,
)

TEMPLATES = {
    "greet": {
        "tg": "Ассалому алайкум! Ман ONeSafe ҳастам — кӯмак мекунам, ки ба фиреби корёбӣ дучор нашавед. "
        "Матни эълони кор, скриншот ё рақами кортро фиристед — месанҷам.",
        "ru": "Здравствуйте! Я ONeSafe — помогаю не попасться на фальшивые вакансии. "
        "Пришлите текст вакансии, скриншот или номер карты — я проверю.",
        "en": "Hello! I'm ONeSafe — I help you avoid fake job offers. "
        "Send me the job ad, a screenshot or the card number — I'll check it.",
    },
    "thanks": {
        "tg": "Саломат бошед! Агар боз савол ё эълони нав пайдо шавад, нависед.",
        "ru": "Пожалуйста! Если появится новая вакансия или вопрос — пишите.",
        "en": "You're welcome! Write any time you get a new offer or question.",
    },
    "ask": {
        "tg": "Албатта! Матни эълон ё паёми миёнаравро ба ин ҷо фиристед (ё скриншот) — месанҷам.",
        "ru": "Конечно! Пришлите сюда текст вакансии или сообщение посредника (или скриншот) — я проверю.",
        "en": "Sure! Send the job ad or the recruiter's message here (or a screenshot) — I'll check it.",
    },
    "default": {
        "tg": "Ман метавонам эълони кор, паёми миёнарав ё рақами корт/телефонро санҷам. "
        "Онро ба ин ҷо фиристед. Барои маслиҳат — тугмаи «🆘 Помощь».",
        "ru": "Я могу проверить вакансию, сообщение посредника или номер карты/телефона. "
        "Пришлите их сюда. Для консультации — кнопка «🆘 Помощь».",
        "en": "I can check a job ad, a recruiter's message or a card/phone number. "
        "Send it here. For advice, tap «🆘 Помощь».",
    },
    "checking": {
        "tg": "Хуб, ҳозир месанҷам.",
        "ru": "Сейчас проверю.",
        "en": "Checking it now.",
    },
}


def detect_lang(text: str, default: str) -> str:
    """Tajik if it looks Tajik (Cyrillic or Latin), Russian if other Cyrillic, English if English words."""
    if TG_LETTERS.search(text):
        return "tg"
    tg_hits = len(TG_WORDS.findall(text))
    if CYRILLIC.search(text):
        # street Tajik is often written without ҳ қ ҷ; one shared word ("ака") is not enough on its own
        return "tg" if tg_hits >= 2 or (tg_hits and default == "tg") else "ru"
    en_hits = len(EN_WORDS.findall(text))
    if tg_hits > en_hits:
        return "tg"
    if en_hits:
        return "en"
    return default


def looks_like_offer(text: str) -> bool:
    """A job offer or recruiter message, worth running the full check on."""
    t = text.strip()
    if CARD_RE.search(t) or PHONE_RE.search(t):
        return True
    if len(t) >= 200:
        return True
    return bool(JOB.search(t) and CONDITION.search(t) and len(t) >= 25)


def rules_reply(messages: list[ChatTurn], lang: str) -> ChatOut:
    text = messages[-1].text.strip()
    rl = detect_lang(text, lang)
    if looks_like_offer(text):
        return ChatOut(intent="check", reply=TEMPLATES["checking"][rl], reply_lang=rl, ad_text=text, fallback=True)
    if THANKS.search(text):
        kind = "thanks"
    elif ASK_CHECK.search(text):
        kind = "ask"
    elif GREETING.search(text):
        kind = "greet"
    else:
        kind = "default"
    return ChatOut(intent="chat", reply=TEMPLATES[kind][rl], reply_lang=rl, fallback=True)


# ---------------------------------------------------------------- LLM


def _contents(messages: list[ChatTurn]) -> list[dict]:
    turns = list(messages)
    while turns and turns[0].role != "user":  # Gemini wants the user first
        turns.pop(0)
    return [
        {"role": "user" if m.role == "user" else "model", "parts": [{"text": m.text[:MAX_TURN_CHARS]}]} for m in turns
    ]


async def llm_reply(messages: list[ChatTurn], lang: str) -> ChatOut:
    out = await llm.generate_json(_contents(messages), ChatLLMOut, system=_system(lang), temperature=0.6, timeout=20)
    reply = _mask_numbers(out.reply.strip())[:MAX_REPLY]
    if not reply:
        raise LLMError("empty reply")
    ad_text = None
    if out.intent == "check":
        ad_text = (out.ad_text or "").strip()
        user_text = messages[-1].text.strip()
        if len(ad_text) < 15:  # the model kept too little: check what the person actually sent
            ad_text = user_text
    return ChatOut(intent=out.intent, reply=reply, reply_lang=out.reply_lang, ad_text=ad_text, fallback=False)


async def reply(messages: list[ChatTurn], lang: str) -> ChatOut:
    if llm.available:
        try:
            return await llm_reply(messages, lang)
        except LLMError as exc:
            log.info("chat LLM failed (%s); using rules", exc)
        except Exception:
            log.exception("chat LLM crashed; using rules")
    return rules_reply(messages, lang)
