"""Country cards from data/countries.json, localized on read."""

from __future__ import annotations

import json
from functools import lru_cache

from app.config import settings
from app.schemas import Contact, CountryDetail, CountrySummary


@lru_cache(maxsize=1)
def _data() -> dict:
    return json.loads((settings.DATA_DIR / "countries.json").read_text(encoding="utf-8"))


def _t(value, lang: str):
    if isinstance(value, dict) and ("ru" in value or "en" in value):
        return value.get(lang) or value.get("ru") or value.get("en")
    return value


def _find(code: str) -> dict | None:
    code = code.upper()
    return next((c for c in _data()["countries"] if c["code"] == code), None)


def list_countries(lang: str) -> list[CountrySummary]:
    return [
        CountrySummary(
            code=c["code"],
            name=_t(c["name"], lang),
            flag=c["flag"],
            has_agreement=c["has_agreement"],
            official_recruitment=c.get("official_recruitment"),
            agreements=[_t(a["title"], lang) for a in c["agreements"]],
            has_details=bool(c.get("details")),
        )
        for c in _data()["countries"]
    ]


def get_country(code: str, lang: str) -> CountryDetail | None:
    c = _find(code)
    if not c:
        return None
    common = _data()["common"]
    d = c.get("details") or {}
    return CountryDetail(
        code=c["code"],
        name=_t(c["name"], lang),
        flag=c["flag"],
        has_agreement=c["has_agreement"],
        official_recruitment=c.get("official_recruitment"),
        agreements=[_t(a["title"], lang) for a in c["agreements"]],
        summary=_t(d.get("summary"), lang),
        where_to_go=_t(d.get("where_to_go") or common["where_to_go"], lang),
        official_channel=_t(d.get("official_channel"), lang),
        rights=[_t(r, lang) for r in d.get("rights", [])] + [_t(r, lang) for r in common["rights"]],
        checklist=[_t(r, lang) for r in d.get("checklist", [])] + [_t(r, lang) for r in common["checklist"]],
        warnings=[_t(r, lang) for r in d.get("warnings", [])],
        contacts=[
            Contact(name=_t(x["name"], lang), phone=x.get("phone"), url=x.get("url"), note=_t(x.get("note"), lang))
            for x in common["contacts"]
        ],
        sources=[_t(a["title"], lang) for a in c["agreements"]],
        disclaimer=_t(common["disclaimer"], lang),
    )


def agreement_countries_text() -> str:
    """'Россия (RU), Казахстан (KZ), …' for the analysis prompt."""
    return ", ".join(f"{_t(c['name'], 'ru')} ({c['code']})" for c in _data()["countries"] if c["has_agreement"])


def country_name(code: str | None, lang: str) -> str | None:
    c = _find(code) if code else None
    return _t(c["name"], lang) if c else code
