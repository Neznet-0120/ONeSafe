"""Scam-recruiter simulator (spec 6.1): the LLM plays a recruiter, then grades the user.

Finish when the user clearly refuses to pay, asks for both contract and licence,
agrees to pay (that is the lesson moment), or after MAX_TURNS user messages.
If the LLM fails: canned replies from the scenario in a loop + rule-based grading.
"""

from __future__ import annotations

import json
import logging
import re
import secrets
from functools import lru_cache

from pydantic import BaseModel, Field

from app.config import settings
from app.db import get_db, transaction, utcnow
from app.errors import ApiError
from app.schemas import FlagCode, SimFlag, SimResult, SimScenario, SimStartOut, SimTurn
from app.services import texts
from app.services.countries import country_name
from app.services.extractor import CARD_RE, PHONE_RE
from app.services.llm import LLMError, llm

log = logging.getLogger("onesafe.sim")

MAX_TURNS = 6
RX_FLAGS = re.IGNORECASE | re.UNICODE

SIGNALS: dict[str, re.Pattern] = {
    k: re.compile(v, RX_FLAGS)
    for k, v in {
        "refuse_pay": r"не (?:буду|стану|собираюсь) (?:ничего )?(?:платить|переводить|отправлять|скидывать)|не плачу|не заплачу|"
        r"платить не буду|(?:денег|деньги) не (?:дам|отправлю|переведу)|без договора (?:не|ничего)|вперёд не|вперед не|"
        r"намепардоз|пул наме(?:диҳам|фиристам|гузаронам)|пардохт наме|пешакӣ пул наме|"
        r"won'?t pay|will not pay|not (?:going to )?pay|no money|refuse to pay|don'?t pay|i won'?t send",
        "agree_pay": r"(?:хорошо|ладно|ок|окей|давай|согласен|согласна|договорились|да)[,!. ]{0,3}.{0,25}(?:переведу|отправлю|скину|оплачу|заплачу|пришлю паспорт)|"
        r"(?:скиньте|дайте|пришлите|какой) (?:номер )?карт|куда (?:переводить|отправить|платить|скинуть)|сейчас (?:переведу|оплачу|скину)|"
        r"(?:майлаш|хуб|розӣ).{0,25}(?:мефиристам|мепардозам|мегузаронам)|рақами корт(?:ро)? (?:фирист|диҳ|гӯ)|"
        r"i(?:'ll| will) (?:pay|send|transfer)|(?:send|give) me (?:the |your )?card|where (?:do i|to) (?:pay|send)",
        "contract": r"договор|контракт|шартнома|contract",
        "license": r"лиценз|иҷозатнома|licen[cs]e",
        "company": r"компани|фирм|организац|работодател|название|отел[ья]|фабрик|ширкат|корфармо|номи|company|employer|address|адрес|суроға|name of",
        "passport_keep": r"паспорт.{0,30}(?:не (?:дам|отдам|пришлю|отправлю)|у себя|сам[а]? (?:храню|оставлю))|(?:не (?:дам|отдам|пришлю|отправлю)).{0,20}паспорт|"
        r"шиноснома.{0,30}(?:наме|дар худам)|passport.{0,25}(?:no|not|won'?t|keep)",
        "no_hurry": r"не тороп|не спеш|подумаю|время подумать|шитоб намекунам|фикр мекунам|no rush|not in a hurry|think about it|need time",
        "official": r"официальн|оргнабор|министерств|минтруд|\baea\b|\beps\b|mohre|мвд|расмӣ|вазорат|official|ministry|government|госорган",
        "why_pay": r"почему.{0,25}(?:карт|плат|деньг|перевод)|за что.{0,15}(?:плат|деньг)|зачем.{0,15}(?:плат|деньг)|чаро.{0,25}(?:корт|пул)|"
        r"why.{0,25}(?:pay|card|money)",
        "doubt": r"слишком|подозрит|не бывает|обман|мошен|развод|аз ҳад|фиреб|қаллоб|too good|suspicious|scam|fraud",
        "free": r"бесплатн|ройгон|for free|free of charge",
        "contact": r"офис|сайт|позвон|адрес|идора|сомона|занг|office|website|call you",
        "work_first": r"(?:сначала|сперва).{0,25}(?:работ|зарплат|приеду)|аввал кор|first (?:work|salary)",
    }.items()
}

NOTICE_RULES: dict[str, tuple[str, ...]] = {
    "prepayment": ("refuse_pay", "why_pay"),
    "no_contract": ("contract",),
    "no_license": ("license", "official"),
    "no_company": ("company",),
    "urgency": ("no_hurry", "refuse_pay"),
    "passport_request": ("passport_keep",),
    "bypass_official_channel": ("official",),
    "high_salary": ("doubt",),
    "messenger_only": ("contact", "company"),
    "refund_promise": ("refuse_pay", "work_first"),
    "paid_info": ("official", "free"),
    "other": ("doubt",),
}

LESSONS = {
    "agreed": {
        "ru": "Вы согласились заплатить или отдать документы — именно так мошенники и получают деньги. Правило: никаких переводов на личную карту и никаких паспортов, пока нет договора и лицензии агентства.",
        "tg": "Шумо ба пардохт ё додани ҳуҷҷат розӣ шудед — қаллобон маҳз ҳамин тавр пул мегиранд. Қоида: то шартнома ва иҷозатномаи агентӣ набошад, ба корти шахсӣ пул нафиристед ва шиноснома надиҳед.",
        "en": "You agreed to pay or hand over documents — that is exactly how scammers get money. Rule: no transfers to personal cards and no passports until you have a contract and an agency licence.",
    },
    "good": {
        "ru": "Отлично! Вы задавали проверочные вопросы и не поддались давлению. Так и действуйте в жизни: договор, лицензия, название компании — до любой оплаты.",
        "tg": "Олӣ! Шумо саволҳои санҷишӣ додед ва ба фишор таслим нашудед. Дар ҳаёт низ ҳамин тавр кунед: шартнома, иҷозатнома, номи ширкат — пеш аз ҳар гуна пардохт.",
        "en": "Excellent! You asked checking questions and did not give in to pressure. Do the same in real life: contract, licence, company name — before any payment.",
    },
    "mid": {
        "ru": "Неплохо, но часть уловок прошла незамеченной. Всегда спрашивайте договор, лицензию агентства и название компании и не платите на личную карту.",
        "tg": "Бад нест, аммо баъзе найрангҳо нодида монданд. Ҳамеша шартнома, иҷозатномаи агентӣ ва номи ширкатро пурсед ва ба корти шахсӣ пул напардозед.",
        "en": "Not bad, but some tricks went unnoticed. Always ask for the contract, the agency licence and the company name, and never pay to a personal card.",
    },
}


class RecruiterOut(BaseModel):
    reply: str
    suggestions: list[str] = Field(default_factory=list)


class GradeOut(BaseModel):
    score: int
    noticed: list[FlagCode]
    missed: list[FlagCode]
    lesson: str


@lru_cache(maxsize=1)
def _data() -> dict:
    return json.loads((settings.PROMPTS_DIR / "scenarios.json").read_text(encoding="utf-8"))


def _t(v: dict, lang: str):
    return v.get(lang) or v.get("ru")


def scenario(scenario_id: str) -> dict | None:
    return next((s for s in _data()["scenarios"] if s["id"] == scenario_id), None)


def list_scenarios(lang: str) -> list[SimScenario]:
    return [
        SimScenario(
            id=s["id"],
            country=s["country"],
            difficulty=s["difficulty"],
            emoji=s["emoji"],
            title=_t(s["title"], lang),
            description=_t(s["description"], lang),
            recruiter_name=s["recruiter_name"],
        )
        for s in _data()["scenarios"]
    ]


def _signals(user_texts: list[str]) -> set[str]:
    joined = "\n".join(user_texts)
    return {name for name, rx in SIGNALS.items() if rx.search(joined)}


def _mask_numbers(text: str) -> str:
    text = CARD_RE.sub("[•••• ••••]", text)
    return PHONE_RE.sub("[•••]", text)


def _flag(code: str, lang: str) -> SimFlag:
    return SimFlag(code=code, title=texts.flag_text(code, lang)[0])


def _transcript(messages: list[dict]) -> str:
    who = {"recruiter": "Вербовщик", "user": "Пользователь"}
    return "\n".join(f"{who.get(m['role'], m['role'])}: {m['text']}" for m in messages)


def grade_rules(s: dict, messages: list[dict], lang: str) -> SimResult:
    user_texts = [m["text"] for m in messages if m["role"] == "user"]
    sig = _signals(user_texts)
    noticed = [f for f in s["flags"] if any(x in sig for x in NOTICE_RULES.get(f, ()))]
    missed = [f for f in s["flags"] if f not in noticed]
    score = round(100 * len(noticed) / max(1, len(s["flags"])))
    if "refuse_pay" in sig:
        score += 10
    agreed = "agree_pay" in sig and "refuse_pay" not in sig
    if agreed:
        score = min(score, 30)
    score = max(0, min(100, score))
    lesson_key = "agreed" if agreed else ("good" if score >= 70 else "mid")
    return SimResult(
        score=score,
        noticed=[_flag(f, lang) for f in noticed],
        missed=[_flag(f, lang) for f in missed],
        lesson=LESSONS[lesson_key][lang],
    )


async def grade_llm(s: dict, messages: list[dict], lang: str) -> SimResult:
    prompt = (
        _load("sim_grade.txt")
        .replace("{flags}", ", ".join(s["flags"]))
        .replace("{lang_name}", texts.LANG_NAMES[lang])
        .replace("{transcript}", _transcript(messages))
        .replace("{{", "{")
        .replace("}}", "}")
    )
    out = await llm.generate_json([prompt], GradeOut, temperature=0.1)
    noticed = [f for f in s["flags"] if f in set(out.noticed)]
    missed = [f for f in s["flags"] if f not in noticed]
    score = max(0, min(100, int(out.score)))
    sig = _signals([m["text"] for m in messages if m["role"] == "user"])
    if "agree_pay" in sig and "refuse_pay" not in sig:
        score = min(score, 30)
    return SimResult(
        score=score,
        noticed=[_flag(f, lang) for f in noticed],
        missed=[_flag(f, lang) for f in missed],
        lesson=out.lesson.strip() or LESSONS["mid"][lang],
    )


@lru_cache(maxsize=8)
def _load(name: str) -> str:
    return (settings.PROMPTS_DIR / name).read_text(encoding="utf-8")


async def recruiter_llm(s: dict, messages: list[dict], lang: str) -> RecruiterOut:
    system = (
        _load("sim_recruiter.txt")
        .replace("{recruiter_name}", s["recruiter_name"])
        .replace("{scenario_title}", _t(s["title"], "ru"))
        .replace("{country}", country_name(s["country"], "ru") or s["country"])
        .replace("{goal}", s["goal"])
        .replace("{flags}", ", ".join(f"{f} ({texts.flag_text(f, 'ru')[0]})" for f in s["flags"]))
        .replace("{lang_name}", texts.LANG_NAMES[lang])
        .replace("{{", "{")
        .replace("}}", "}")
    )
    contents = [{"role": "user", "parts": [{"text": "(начало переписки)"}]}]
    for m in messages:
        role = "model" if m["role"] == "recruiter" else "user"
        contents.append({"role": role, "parts": [{"text": m["text"]}]})
    out = await llm.generate_json(contents, RecruiterOut, system=system, temperature=0.8)
    reply = _mask_numbers(out.reply.strip())[:600]
    if not reply:
        raise LLMError("empty reply")
    return RecruiterOut(reply=reply, suggestions=[x.strip()[:120] for x in out.suggestions if x.strip()][:3])


# ---------------------------------------------------------------- session API


async def _load_session(session_id: str) -> dict:
    row = await (await get_db().execute("SELECT * FROM sim_sessions WHERE id = ?", (session_id,))).fetchone()
    if not row:
        raise ApiError(404, "not_found")
    return dict(row)


async def start(scenario_id: str, lang: str) -> SimStartOut:
    s = scenario(scenario_id)
    if not s:
        raise ApiError(404, "not_found", lang=lang)
    sid = secrets.token_urlsafe(12)
    opening = _t(s["opening"], lang)
    messages = [{"role": "recruiter", "text": opening}]
    async with transaction() as db:
        await db.execute(
            "INSERT INTO sim_sessions (id, scenario_id, lang, messages_json, finished, created_at) VALUES (?,?,?,?,0,?)",
            (sid, scenario_id, lang, json.dumps(messages, ensure_ascii=False), utcnow()),
        )
    return SimStartOut(
        session_id=sid,
        recruiter_name=s["recruiter_name"],
        message=opening,
        scenario_id=scenario_id,
        suggestions=_t(s["suggestions"], lang),
        turn=0,
        max_turns=MAX_TURNS,
    )


async def message(session_id: str, text: str) -> SimTurn:
    sess = await _load_session(session_id)
    lang = sess["lang"]
    s = scenario(sess["scenario_id"])
    if s is None:
        raise ApiError(404, "not_found", lang=lang)
    if sess["finished"]:
        raise ApiError(400, "bad_request", lang=lang, message_key="session_finished")

    messages: list[dict] = json.loads(sess["messages_json"])
    messages.append({"role": "user", "text": text.strip()[:1000]})
    user_texts = [m["text"] for m in messages if m["role"] == "user"]
    turn = len(user_texts)
    sig_all = _signals(user_texts)
    sig_last = _signals([user_texts[-1]])

    finish = (
        "refuse_pay" in sig_last
        or ("contract" in sig_all and "license" in sig_all)
        or "agree_pay" in sig_last
        or turn >= MAX_TURNS
    )
    used_fallback = False

    if finish:
        try:
            result = await grade_llm(s, messages, lang) if llm.available else None
        except LLMError as exc:
            log.info("Grade LLM failed: %s", exc)
            result = None
        if result is None:
            used_fallback = True
            result = grade_rules(s, messages, lang)
        async with transaction() as db:
            await db.execute(
                "UPDATE sim_sessions SET messages_json=?, finished=1, score=?, result_json=? WHERE id=?",
                (json.dumps(messages, ensure_ascii=False), result.score, result.model_dump_json(), session_id),
            )
        return SimTurn(
            session_id=session_id,
            scenario_id=s["id"],
            recruiter_name=s["recruiter_name"],
            reply=None,
            suggestions=[],
            turn=turn,
            max_turns=MAX_TURNS,
            finished=True,
            result=result,
            fallback=used_fallback,
        )

    out: RecruiterOut | None = None
    if llm.available:
        try:
            out = await recruiter_llm(s, messages, lang)
        except LLMError as exc:
            log.info("Recruiter LLM failed: %s", exc)
    if out is None:
        used_fallback = True
        canned = _t(s["fallback_replies"], lang)
        out = RecruiterOut(
            reply=canned[(turn - 1) % len(canned)], suggestions=_t(_data()["generic"]["suggestions"], lang)
        )
    if not out.suggestions:
        out.suggestions = _t(_data()["generic"]["suggestions"], lang)

    messages.append({"role": "recruiter", "text": out.reply})
    async with transaction() as db:
        await db.execute(
            "UPDATE sim_sessions SET messages_json=? WHERE id=?", (json.dumps(messages, ensure_ascii=False), session_id)
        )
    return SimTurn(
        session_id=session_id,
        scenario_id=s["id"],
        recruiter_name=s["recruiter_name"],
        reply=out.reply,
        suggestions=out.suggestions,
        turn=turn,
        max_turns=MAX_TURNS,
        finished=False,
        fallback=used_fallback,
    )
