"""/api/reports (anonymous fraud reports) and /api/identifier (pre-payment check)."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Query, Request

from app.config import settings
from app.db import get_db, transaction, utcnow, vec_to_blob
from app.deps import client_ip, norm_lang, rate_limit
from app.errors import ApiError
from app.schemas import IdentifierInfo, IdentifierMatch, ReportCreate, ReportCreated
from app.services import texts
from app.services.extractor import mask_cards
from app.services.hashing import Identifier, classify, keyed_hash, make_card, make_phone, make_username_or_url
from app.services.llm import llm
from app.services.matcher import identifier_info, lookup_identifiers, report_index

log = logging.getLogger("onesafe.reports")
router = APIRouter(tags=["reports"])

_background: set[asyncio.Task] = set()
DEVICE_ID_RE = re.compile(r"[A-Za-z0-9_-]{8,64}")


def reporter_hashes(request: Request) -> tuple[str, str]:
    """(reporter_hash, ip_hash). Reporter = optional X-Device-Id (random id the app keeps in localStorage),
    else the IP. Both are stored only as HMAC."""
    ip = client_ip(request)
    device = (request.headers.get("x-device-id") or "").strip()
    reporter = f"dev:{device}" if DEVICE_ID_RE.fullmatch(device) else f"ip:{ip}"
    return keyed_hash("reporter", reporter), keyed_hash("ip", ip)


def identifier_level(count: int) -> tuple[str, str]:
    """(risk_level, advice key) by the number of distinct reporters."""
    if count >= settings.COMPLAINTS_HIGH:
        return "high", "reported"
    if count > 0:
        return "medium", "unconfirmed"
    return "unknown", "clean"


async def _embed_report_later(report_id: int, text: str) -> None:
    vec = await llm.embed_one(text)
    if vec is None:
        return
    async with transaction() as db:
        await db.execute("UPDATE reports SET embedding = ? WHERE id = ?", (vec_to_blob(vec), report_id))
    report_index.set_embedding(report_id, vec)


@router.post(
    "/api/reports",
    response_model=ReportCreated,
    status_code=201,
    dependencies=[Depends(rate_limit("reports", 10))],
    summary="Create an anonymous fraud report",
)
async def create_report(body: ReportCreate, request: Request):
    lang = body.lang or norm_lang(request.query_params.get("lang") or request.cookies.get("lang"), default="ru")
    db = get_db()

    country = None
    if body.country:
        country = body.country.strip().upper()
        if not re.fullmatch(r"[A-Z]{2}", country):
            raise ApiError(400, "bad_request", lang=lang)

    idents: list[Identifier] = []
    for raw, maker in ((body.phone, make_phone), (body.card, make_card), (body.username_or_url, make_username_or_url)):
        if raw:
            ident = maker(raw)
            if ident is None:
                raise ApiError(400, "bad_request", lang=lang, message_key="invalid_identifier")
            idents.append(ident)

    ad_text = mask_cards(body.ad_text) if body.ad_text else None
    if body.check_id is not None:
        row = await (
            await db.execute(
                "SELECT input_text, extracted_text, identifiers_json FROM checks WHERE id = ?", (body.check_id,)
            )
        ).fetchone()
        if not row:
            raise ApiError(404, "not_found", lang=lang)
        # Identifiers the body did not give are taken from the check (cards are never sent to the
        # client at all; the Telegram bot sends only check_id).
        group = {"phone": "phone", "card": "card", "username": "handle", "url": "handle"}
        given = {group[i.kind] for i in idents}
        for item in json.loads(row["identifiers_json"] or "[]"):
            if group.get(item["kind"]) not in given:
                idents.append(Identifier(item["kind"], "", item["value_hash"], item["display"]))
        if not ad_text:
            ad_text = "\n".join(p for p in (row["input_text"], row["extracted_text"]) if p) or None

    if not (idents or ad_text):
        raise ApiError(400, "bad_request", lang=lang)

    seen: set[str] = set()
    idents = [i for i in idents if not (i.value_hash in seen or seen.add(i.value_hash))]

    reporter_hash, ip_hash = reporter_hashes(request)
    since = (datetime.now(UTC) - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    created_at = utcnow()
    async with transaction() as tx:
        # Daily cap per IP, checked in the same transaction as the insert so parallel requests can't slip past it.
        row = await (
            await tx.execute(
                "SELECT COUNT(*) AS n FROM reports WHERE ip_hash = ? AND created_at >= ?", (ip_hash, since)
            )
        ).fetchone()
        if row["n"] >= settings.REPORTS_PER_IP_DAY:
            raise ApiError(429, "rate_limited", lang=lang)
        cur = await tx.execute(
            """INSERT INTO reports (created_at, check_id, scheme_type, country, channel, ad_text, lang,
                                    reporter_hash, ip_hash) VALUES (?,?,?,?,?,?,?,?,?)""",
            (created_at, body.check_id, body.scheme_type, country, body.channel, ad_text, lang, reporter_hash, ip_hash),
        )
        report_id = cur.lastrowid
        await tx.executemany(
            "INSERT INTO identifiers (report_id, kind, value_hash, display) VALUES (?,?,?,?)",
            [(report_id, i.kind, i.value_hash, i.display) for i in idents],
        )

    report_index.add(report_id, created_at, body.scheme_type, country, ad_text, None)
    if ad_text and llm.available:
        task = asyncio.create_task(_embed_report_later(report_id, ad_text))
        _background.add(task)
        task.add_done_callback(_background.discard)

    matches = await lookup_identifiers(idents)
    return ReportCreated(
        report_id=report_id, message=texts.REPORT_THANKS[lang], created_at=created_at, identifiers=matches
    )


@router.get(
    "/api/identifier",
    response_model=IdentifierInfo,
    dependencies=[Depends(rate_limit("identifier", 60))],
    summary="Check a phone / card / @username / link before paying",
)
async def check_identifier(
    request: Request, value: str = Query(..., min_length=1, max_length=300), lang: str | None = Query(None)
):
    lang = norm_lang(lang or request.cookies.get("lang"), default="ru")
    ident = classify(value)
    if ident is None:
        raise ApiError(400, "bad_request", lang=lang, message_key="invalid_identifier")
    count, last, schemes = await identifier_info(ident)
    risk, advice = identifier_level(count)
    return IdentifierInfo(
        kind=ident.kind,
        display=ident.display,
        reports_count=count,
        last_report_at=last,
        schemes=[s for s in schemes if s],
        risk_level=risk,
        advice=texts.IDENTIFIER_ADVICE[advice][lang],
    )


__all__ = ["router", "IdentifierMatch"]
