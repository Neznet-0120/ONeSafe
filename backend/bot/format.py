"""Turns API answers into short Telegram messages: the verdict first, then at most 3 reasons and 3 steps."""

from __future__ import annotations

import re
from html import escape

from bot.texts import ACTIONS, CHANNELS, LANG_BUTTONS, t

MAX_FLAGS = 3


def short(text: str | None, limit: int = 260) -> str:
    """First sentences of text, at most `limit` characters."""
    text = re.sub(r"\s+", " ", text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    return cut[: end + 1] if end > limit // 3 else cut.rstrip() + "…"


def inline(rows: list[list[tuple[str, str]]]) -> dict:
    return {"inline_keyboard": [[{"text": label, "callback_data": data} for label, data in row] for row in rows]}


def main_menu(lang: str) -> dict:
    """Persistent big buttons under the input field: no commands to remember."""
    return {
        "keyboard": [
            [{"text": t("btn_check", lang)}, {"text": t("btn_number", lang)}],
            [{"text": t("btn_help", lang)}, {"text": t("btn_lang", lang)}],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
    }


def lang_keyboard() -> dict:
    return inline([[(label, f"l:{code}") for code, label in LANG_BUTTONS]])


def channel_keyboard(check_id: int, lang: str) -> dict:
    rows = [
        [(label, f"rc:{check_id}:{code}") for code, label in CHANNELS[:2]],
        [(label, f"rc:{check_id}:{code}") for code, label in CHANNELS[2:]]
        + [(t("btn_other", lang), f"rc:{check_id}:other")],
    ]
    return inline(rows)


def check_message(res: dict, lang: str, transcript: str | None = None) -> tuple[str, dict | None]:
    risk = res.get("risk_level") or "unknown"
    parts: list[str] = []
    if transcript:
        parts.append(f"{t('heard', lang)} «{escape(short(transcript, 300))}»")
    if res.get("topic") == "not_job" and risk == "unknown":
        parts.append(t("head_not_job", lang))
        if res.get("summary"):
            parts.append(escape(short(res["summary"])))
        parts.append(t("not_job_tips", lang))
        return "\n\n".join(parts), None
    parts.append(t(f"head_{risk}", lang))

    summary = short(res.get("summary"))
    if summary and risk != "unknown":
        parts.append(escape(summary))

    evidence = [
        t("complaints", lang, display=escape(m["display"]), n=m["reports_count"])
        for m in (res.get("matches") or {}).get("identifiers", [])
    ]
    similar = (res.get("matches") or {}).get("similar_reports") or []
    if similar:
        evidence.append(t("similar", lang, n=len(similar)))
    flags = [f"• {escape(f['title'])}" for f in (res.get("red_flags") or [])[:MAX_FLAGS]]
    if flags or evidence:
        parts.append("\n".join([t("why", lang)] + evidence + flags))

    steps = ACTIONS[risk][lang] if lang in ACTIONS[risk] else ACTIONS[risk]["tg"]
    parts.append("\n".join([t("todo", lang)] + [f"{i}. {escape(s)}" for i, s in enumerate(steps, 1)]))
    if res.get("fallback"):
        parts.append(t("offline_note", lang))

    cid = res.get("check_id")
    if risk == "unknown" or cid is None:
        return "\n\n".join(parts), None
    rows = [[(t("btn_questions", lang), f"q:{cid}")]]
    if risk in ("high", "medium"):
        rows[0].append((t("btn_report", lang), f"r:{cid}"))
    rows.append([(t("btn_who_helps", lang), f"h:{cid}")])
    return "\n\n".join(parts), inline(rows)


def questions_message(res: dict, lang: str) -> list[str]:
    """Two messages: the questions, and the ready reply alone (tap to copy)."""
    qs = "\n".join(f"{i}. {escape(q)}" for i, q in enumerate(res.get("questions") or [], 1))
    out = [f"{t('questions', lang)}\n{qs}"]
    if res.get("suggested_reply"):
        out.append(f"{t('reply', lang)}\n<code>{escape(res['suggested_reply'])}</code>")
    return out


SIGNAL_ICON = {"high": "🔴", "medium": "🟡", "info": "ℹ️"}
RISK_ICON = {"high": "🔴", "medium": "🟡", "low": "🟢", "unknown": "⚪"}


def signal_lines(signals: list[dict], *, skip: tuple[str, ...] = (), limit: int = 3) -> list[str]:
    out = []
    for s in signals:
        if s["code"] in skip:
            continue
        line = f"{SIGNAL_ICON.get(s['level'], '•')} <b>{escape(s['title'])}</b>\n{escape(short(s['explanation'], 260))}"
        if s.get("legal_ref"):
            line += f"\n<i>{escape(s['legal_ref'])}</i>"
        out.append(line)
        if len(out) == limit:
            break
    return out


SOCIAL_PLATFORMS = ("instagram", "facebook", "vk", "ok", "telegram", "tiktok", "youtube")


def _link_label(src: dict) -> str:
    """Social networks by name ("Instagram"), other pages by their site ("antijob.net")."""
    return src.get("platform_name") or src["title"] if src.get("platform") in SOCIAL_PLATFORMS else src["title"]


def web_message(res: dict, lang: str) -> str:
    """Internet check: raised risk, conclusion, where we looked, findings with links, advice, reply to copy."""
    parts = [t("web_title", lang)]
    risk = res.get("risk_level") or "unknown"
    if res.get("raised") and risk in ("high", "medium"):
        parts.append(t("web_raised", lang, icon=RISK_ICON[risk], word=t(f"risk_word_{risk}", lang)))
    parts.append(f"<b>{escape(res.get('conclusion') or res.get('summary') or '')}</b>")
    platforms = res.get("platforms") or []
    if platforms:
        where = ", ".join(
            escape(t("web_found_on", lang, name=p["name"], n=p["found"]) if p.get("found") else p["name"])
            for p in platforms
        )
        parts.append(t("web_where", lang, where=where))
    findings = (res.get("findings") or [])[:6]
    if findings:
        parts.append(t("web_found_title", lang))
    for f in findings:
        line = f"{SIGNAL_ICON.get(f['level'], '•')} {escape(short(f['text'], 300))}"
        links = [
            f'<a href="{escape(s["url"], quote=True)}">{escape(_link_label(s))}</a>'
            for s in (f.get("sources") or [])[:2]
            if str(s.get("url", "")).startswith(("https://", "http://"))
        ]
        if links:
            line += "\n   ↳ " + ", ".join(links)
        parts.append(line)
    if res.get("advice"):
        parts.append(t("web_advice", lang, text=escape(res["advice"])))
    if res.get("suggested_reply"):
        parts.append(f"{t('web_reply', lang)}\n<code>{escape(res['suggested_reply'])}</code>")
    if res.get("searched"):
        parts.append(f"<i>{escape(t('web_searched', lang, what=', '.join(res['searched'][:5])))}</i>")
    return "\n\n".join(p for p in parts if p)


def identifier_message(info: dict, lang: str) -> str:
    """Complaint count first, then what else we know (links, lookups, card). Never "safe" for zero reports."""
    count = info.get("reports_count", 0)
    risk = info.get("risk_level") or "unknown"
    key = ("id_high" if risk == "high" else "id_medium") if count else "id_unknown"
    head = t(key, lang, display=escape(info["display"]), n=count)
    if not count and risk in ("high", "medium"):  # e.g. many people checked it: not "no reports" grey
        head = head.replace("⚪", RISK_ICON[risk], 1)
    parts = [head, *signal_lines(info.get("signals") or [], skip=("reported", "reported_weak"))]
    if count:
        parts.append(escape(info.get("advice") or ""))
    return "\n\n".join(p for p in parts if p)


def pay_question_keyboard(lang: str) -> dict:
    return inline([[(t("pay_yes", lang), "pq:y")], [(t("pay_no", lang), "pq:n")]])


def pay_result_message(res: dict, lang: str) -> str:
    risk = res.get("risk_level") or "unknown"
    parts = [f"{RISK_ICON.get(risk, '⚪')} <b>{escape(res.get('summary') or '')}</b>"]
    parts += signal_lines(
        res.get("signals") or [], skip=("reported", "reported_weak", "card_national", "card_international")
    )
    steps = res.get("steps") or []
    if steps:
        parts.append("\n".join(f"{n}. {escape(s)}" for n, s in enumerate(steps[:3], start=1)))
    return "\n\n".join(parts)


def country_help_message(c: dict, lang: str) -> str:
    parts = [t("help_country", lang, flag=c.get("flag") or "", name=escape(c.get("name") or ""))]
    if c.get("official_channel"):
        parts.append(f"{t('official_channel', lang)}\n{escape(short(c['official_channel'], 400))}")
    if c.get("where_to_go"):
        parts.append(escape(short(c["where_to_go"], 500)))
    contacts = []
    for x in c.get("contacts") or []:
        line = f"• <b>{escape(x['name'])}</b>"
        if x.get("phone"):
            line += f" — {escape(x['phone'])}"
        if x.get("note"):
            line += f"\n  {escape(x['note'])}"
        contacts.append(line)
    if contacts:
        parts.append("\n".join(contacts))
    return "\n\n".join(parts)
