"""Pre-payment check (/api/pay-check), agency licence lookup, partner API for banks and authorities."""

from __future__ import annotations

import hmac
import logging

from fastapi import APIRouter, Depends, Header, Query, Request

from app.config import settings
from app.deps import limiter, norm_lang, rate_limit
from app.errors import ApiError
from app.routers.reports import reporter_hashes
from app.schemas import AgencyCheck, IdentifierInfo, PayCheckIn, PayCheckResult
from app.services import paycheck
from app.services.hashing import classify

log = logging.getLogger("onesafe.pay")
router = APIRouter(tags=["pay"])


@router.post(
    "/api/pay-check",
    response_model=PayCheckResult,
    dependencies=[Depends(rate_limit("identifier", 60))],
    summary="Before paying: the situation (answers) + the number (complaints, links, lookups, card) → verdict",
)
async def pay_check(body: PayCheckIn, request: Request):
    lang = norm_lang(body.lang or request.cookies.get("lang"), default="ru")
    if paycheck.is_empty(body):
        raise ApiError(400, "bad_request", lang=lang, message_key="empty_pay_check")
    ident = None
    if body.value:
        ident = classify(body.value)
        if ident is None:
            raise ApiError(400, "bad_request", lang=lang, message_key="invalid_identifier")
    reporter, _ = reporter_hashes(request)
    return await paycheck.pay_check(body, ident, lang, reporter)


@router.get(
    "/api/agencies/check",
    response_model=AgencyCheck,
    dependencies=[Depends(rate_limit("identifier", 60))],
    summary="Is this recruitment agency on the official licence list?",
)
async def agency_check(request: Request, q: str = Query(..., min_length=2, max_length=200), lang: str | None = None):
    lang = norm_lang(lang or request.cookies.get("lang"), default="ru")
    result, _ = paycheck.agency_check(q.strip(), lang)
    return result


def partner_name(x_partner_key: str | None = Header(None)) -> str:
    """Partner (bank / authority) by its API key from PARTNER_KEYS. Constant-time compare."""
    key = (x_partner_key or "").strip()
    for known, name in settings.PARTNER_KEYS.items():
        if key and hmac.compare_digest(key, known):
            return name
    raise ApiError(401, "unauthorized")


@router.get(
    "/api/partner/identifier",
    response_model=IdentifierInfo,
    tags=["partner"],
    summary="For banks and authorities (X-Partner-Key): reports on a card / phone before crediting a transfer",
)
async def partner_identifier(
    value: str = Query(..., min_length=1, max_length=300),
    lang: str | None = Query(None),
    partner: str = Depends(partner_name),
):
    if not limiter.check("partner", partner, 600):
        raise ApiError(429, "rate_limited")
    lang = norm_lang(lang, default="ru")
    ident = classify(value)
    if ident is None:
        raise ApiError(400, "bad_request", lang=lang, message_key="invalid_identifier")
    info = await paycheck.identifier_report(ident, lang, reporter_hash=None, record=False)
    log.info("partner lookup: %s kind=%s risk=%s", partner, ident.kind, info.risk_level)
    return info
