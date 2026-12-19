"""Country cards ("Before departure")."""

from __future__ import annotations

from fastapi import APIRouter, Query, Request

from app.deps import norm_lang
from app.errors import ApiError
from app.schemas import CountryDetail, CountrySummary
from app.services.countries import get_country, list_countries

router = APIRouter(prefix="/api/countries", tags=["countries"])


@router.get("", response_model=list[CountrySummary], summary="Countries with labour migration agreements")
async def countries(request: Request, lang: str | None = Query(None)):
    return list_countries(norm_lang(lang or request.cookies.get("lang")))


@router.get(
    "/{code}", response_model=CountryDetail, summary="Country card: agreements, official route, rights, checklist"
)
async def country(code: str, request: Request, lang: str | None = Query(None)):
    lang = norm_lang(lang or request.cookies.get("lang"))
    detail = get_country(code, lang)
    if detail is None:
        raise ApiError(404, "not_found", lang=lang)
    return detail
