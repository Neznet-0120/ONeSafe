"""Pre-payment check: judge the SITUATION, use the number only as one more signal.

A scammer changes the card in a minute, so "no reports" must never read as "safe". Signals:

* number: complaints from distinct people; links to reported details through shared complaints (a new card
  reported together with an old Telegram account); how many OTHER people checked it recently (one card is
  sent to many victims); card checksum and payment system.
* situation (the user's answers): pay to a personal card / cash, fee "for the job", visa via a private person,
  no contract, no licence; official route for the destination country.
* agency: is it on the official licence list (only when the list is loaded).

Verdict: any "high" signal → high; any "medium" → medium; all answers point to a lawful payment → low;
otherwise unknown. "info" signals explain but never change the verdict.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.config import settings
from app.db import get_db, transaction, utcnow
from app.schemas import (
    AgencyCheck,
    AgencyMatch,
    CardInfo,
    IdentifierInfo,
    LinkedIdentifier,
    PayCheckIn,
    PayCheckResult,
    PaySignal,
)
from app.services import agencies, countries, pay_texts, texts
from app.services.cards import card_facts
from app.services.hashing import Identifier
from app.services.legal import legal_index
from app.services.matcher import identifier_info

LEVEL_ORDER = {"high": 0, "medium": 1, "info": 2}
# Countries missing from data/countries.json that card systems point to.
EXTRA_COUNTRY_NAMES = {
    "UZ": {"ru": "Узбекистан", "tg": "Ӯзбекистон", "en": "Uzbekistan"},
    "TJ": {"ru": "Таджикистан", "tg": "Тоҷикистон", "en": "Tajikistan"},
}
# Situation signals reuse the analyzer's flag texts (and their law articles) where the meaning is the same.
FLAG_REUSE = {"no_contract": "no_contract", "no_license": "no_license"}


def _ago(days: float) -> str:
    return (datetime.now(UTC) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _country(code: str | None, lang: str) -> str:
    if not code:
        return ""
    extra = EXTRA_COUNTRY_NAMES.get(code.upper())
    if extra:
        return extra[lang]
    return countries.country_name(code.upper(), lang) or code.upper()


def signal(code: str, level: str, lang: str, legal_ref: str | None = None, **fmt) -> PaySignal:
    if code in FLAG_REUSE:
        title, expl = texts.FLAG_TEXTS[FLAG_REUSE[code]][lang]
        art = texts.FLAG_LAW_ARTICLE.get(FLAG_REUSE[code])
        legal_ref = legal_ref or (legal_index.law_label(art, lang) if art else None)
    else:
        title, expl = pay_texts.SIGNALS[code][lang]
    return PaySignal(
        code=code, level=level, title=title.format(**fmt), explanation=expl.format(**fmt), legal_ref=legal_ref
    )


def sort_signals(signals: list[PaySignal]) -> list[PaySignal]:
    return sorted(signals, key=lambda s: LEVEL_ORDER[s.level])


# ---------------------------------------------------------------------------------------------- number


async def record_lookup(ident: Identifier, reporter_hash: str) -> None:
    """Remember that this person checked this number (HMAC only). Old rows are purged on the way."""
    async with transaction() as db:
        await db.execute(
            "DELETE FROM identifier_lookups WHERE created_at < ? AND seeded = 0", (_ago(settings.LOOKUPS_KEEP_DAYS),)
        )
        await db.execute(
            "INSERT INTO identifier_lookups (created_at, value_hash, reporter_hash) VALUES (?, ?, ?)",
            (utcnow(), ident.value_hash, reporter_hash),
        )


async def lookups_recent(value_hash: str, exclude_reporter: str | None) -> int:
    row = await (
        await get_db().execute(
            """SELECT COUNT(DISTINCT reporter_hash) AS n FROM identifier_lookups
               WHERE value_hash = ? AND created_at >= ? AND reporter_hash != ?""",
            (value_hash, _ago(settings.LOOKUPS_WINDOW_DAYS), exclude_reporter or ""),
        )
    ).fetchone()
    return row["n"] or 0


async def linked_identifiers(value_hash: str, limit: int = 3) -> list[LinkedIdentifier]:
    """Other details that appeared in the same complaints, with their own distinct-reporter counts."""
    rows = await (
        await get_db().execute(
            """SELECT other.kind, other.display, other.value_hash,
                      (SELECT COUNT(DISTINCT COALESCE(r.reporter_hash, 'r' || r.id))
                         FROM identifiers x JOIN reports r ON r.id = x.report_id
                        WHERE x.value_hash = other.value_hash) AS n
                 FROM identifiers me
                 JOIN identifiers other ON other.report_id = me.report_id AND other.value_hash != me.value_hash
                WHERE me.value_hash = ?
                GROUP BY other.value_hash
                ORDER BY n DESC
                LIMIT ?""",
            (value_hash, limit),
        )
    ).fetchall()
    return [LinkedIdentifier(kind=r["kind"], display=r["display"], reports_count=r["n"]) for r in rows]


def card_info(ident: Identifier) -> CardInfo | None:
    if ident.kind != "card":
        return None
    f = card_facts(ident.value)
    return CardInfo(valid=f.valid, system=f.system, system_name=f.system_name, country=f.country)


def number_signals(
    count: int,
    linked: list[LinkedIdentifier],
    lookups: int,
    card: CardInfo | None,
    lang: str,
    destination: str | None = None,
) -> list[PaySignal]:
    out: list[PaySignal] = []
    if count >= settings.COMPLAINTS_HIGH:
        out.append(signal("reported", "high", lang, n=count))
    elif count > 0:
        out.append(signal("reported_weak", "medium", lang, n=count))
    if linked:
        top = linked[0]
        if top.reports_count >= settings.COMPLAINTS_HIGH:
            out.append(signal("linked_scam", "high", lang, display=top.display, n=top.reports_count))
        else:
            out.append(signal("linked", "medium", lang, display=top.display, n=top.reports_count))
    if lookups >= settings.LOOKUPS_ALERT:
        out.append(signal("many_lookups", "medium", lang, n=lookups, days=settings.LOOKUPS_WINDOW_DAYS))
    if card:
        if not card.valid:
            out.append(signal("card_invalid", "info", lang))
        if card.system_name and card.country:
            out.append(
                signal("card_national", "info", lang, system=card.system_name, country=_country(card.country, lang))
            )
            dest = (destination or "").upper()
            if dest and card.country not in (dest, "TJ"):
                out.append(
                    signal(
                        "card_foreign",
                        "medium",
                        lang,
                        system=card.system_name,
                        country=_country(card.country, lang),
                        dest=_country(dest, lang),
                    )
                )
        elif card.system_name:
            out.append(signal("card_international", "info", lang, system=card.system_name))
    return out


def verdict(signals: list[PaySignal], lawful: bool = False) -> str:
    levels = {s.level for s in signals}
    if "high" in levels:
        return "high"
    if "medium" in levels:
        return "medium"
    return "low" if lawful else "unknown"


ADVICE_BY_RISK = {"high": "reported", "medium": "unconfirmed", "low": "clean", "unknown": "clean"}


async def identifier_report(
    ident: Identifier,
    lang: str,
    *,
    reporter_hash: str | None,
    destination: str | None = None,
    record: bool = True,
) -> IdentifierInfo:
    """Everything we know about one number. record=False for partners (banks): their lookups are not victims."""
    count, last, schemes = await identifier_info(ident)
    linked = await linked_identifiers(ident.value_hash)
    lookups = await lookups_recent(ident.value_hash, reporter_hash)
    card = card_info(ident)
    if record and reporter_hash:
        await record_lookup(ident, reporter_hash)
    signals = sort_signals(number_signals(count, linked, lookups, card, lang, destination))
    risk = verdict(signals)
    return IdentifierInfo(
        kind=ident.kind,
        display=ident.display,
        reports_count=count,
        last_report_at=last,
        schemes=[s for s in schemes if s],
        risk_level=risk,
        advice=texts.IDENTIFIER_ADVICE[ADVICE_BY_RISK[risk]][lang],
        linked=linked,
        lookups_recent=lookups,
        card=card,
        signals=signals,
    )


# ---------------------------------------------------------------------------------------------- situation


def situation_signals(body: PayCheckIn, lang: str) -> list[PaySignal]:
    out: list[PaySignal] = []
    if body.pay_to == "personal_card":
        out.append(signal("personal_payment", "high", lang))
    elif body.pay_to == "cash":
        out.append(signal("cash_payment", "high", lang))
    if body.purpose == "job_place":
        out.append(signal("job_fee", "high", lang))
    elif body.purpose == "visa":
        out.append(signal("visa_fee", "medium", lang))
    if body.contract == "no":
        out.append(signal("no_contract", "high", lang))
    if body.license == "no":
        out.append(signal("no_license", "medium", lang))
    if body.country:
        c = countries.get_country(body.country.upper(), lang)
        if c and c.official_recruitment and c.official_channel:
            out.append(signal("official_channel", "info", lang, channel=c.official_channel))
    return out


def lawful_answers(body: PayCheckIn) -> bool:
    return body.pay_to == "company_account" and body.contract == "yes" and body.license == "yes"


# ---------------------------------------------------------------------------------------------- agency


def agency_check(query: str, lang: str) -> tuple[AgencyCheck, PaySignal]:
    reg = agencies.registry
    if not reg.loaded:
        return AgencyCheck(query=query, status="registry_unavailable"), signal(
            "agency_registry_unavailable", "info", lang
        )
    found = reg.find(query)
    today = datetime.now(UTC).date()
    matches = [
        AgencyMatch(
            name=a.name,
            license_no=a.license_no,
            valid_until=a.valid_until,
            phone=a.phone,
            address=a.address,
            expired=a.expired(today),
        )
        for a in found
    ]
    meta = {"source": reg.source, "updated": reg.updated}
    if not matches:
        return AgencyCheck(query=query, status="not_found", **meta), signal(
            "agency_not_found", "medium", lang, query=query
        )
    valid = [m for m in matches if not m.expired]
    if valid:
        m = valid[0]
        return AgencyCheck(query=query, status="licensed", matches=matches, **meta), signal(
            "agency_licensed", "info", lang, name=m.name, license=m.license_no or "—"
        )
    m = matches[0]
    return AgencyCheck(query=query, status="expired", matches=matches, **meta), signal(
        "agency_expired", "high", lang, name=m.name, until=m.valid_until or "—"
    )


# ---------------------------------------------------------------------------------------------- all together


def is_empty(body: PayCheckIn) -> bool:
    return not (body.value or body.agency) and all(
        v == "unknown" for v in (body.pay_to, body.purpose, body.contract, body.license)
    )


async def pay_check(body: PayCheckIn, ident: Identifier | None, lang: str, reporter_hash: str) -> PayCheckResult:
    signals: list[PaySignal] = []
    info = None
    if ident:
        info = await identifier_report(ident, lang, reporter_hash=reporter_hash, destination=body.country)
        signals += info.signals
    signals += situation_signals(body, lang)
    agency = None
    agency_ok = True
    if body.agency:
        agency, sig = agency_check(body.agency, lang)
        signals.append(sig)
        agency_ok = agency.status in ("licensed", "registry_unavailable")
    signals = sort_signals(signals)
    risk = verdict(signals, lawful=lawful_answers(body) and agency_ok)
    return PayCheckResult(
        risk_level=risk,
        summary=pay_texts.SUMMARY[risk][lang],
        signals=signals,
        steps=pay_texts.STEPS[risk][lang],
        identifier=info,
        agency=agency,
    )
