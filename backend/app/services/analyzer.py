"""The full check pipeline (spec 5.1).

1. Screenshot → the LLM returns extracted_text in the same JSON as the analysis (one call).
2. Regex extraction of phones, cards, @usernames, links.
3. In parallel: embedding → similar reports; identifier lookup; legal fragments.
4. LLM analysis with analyze.txt (+ legal fragments + agreement countries).
5. Rules on top of the LLM (DB matches → ≥ high, no invented legal refs, short text → unknown…).
6. Build the contract response, save to `checks`.
Any LLM failure → rule-based fallback with fallback=true. The pipeline never raises
for analysis reasons, so the demo never hangs.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import time
from dataclasses import dataclass, field

import numpy as np

from app.config import settings
from app.db import get_db, transaction, utcnow, vec_to_blob
from app.schemas import (
    Analysis,
    CheckResult,
    ExtractedIdentifier,
    IdentifierMatch,
    LegalSource,
    Matches,
    RedFlag,
    ReportPrefill,
    SimilarReport,
)
from app.services import fallback, texts
from app.services.countries import agreement_countries_text
from app.services.extractor import extract, mask_cards
from app.services.hashing import Identifier
from app.services.legal import Chunk, legal_index
from app.services.llm import LLMError, llm
from app.services.matcher import lookup_identifiers, report_index

log = logging.getLogger("onesafe.analyzer")

MIN_TEXT = 30
READABLE_AD = 100
# Gemini sometimes slips Persian-script words into Tajik (e.g. "دقت"). Our users read Cyrillic only.
ARABIC_SCRIPT = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")


def _readable(s: str | None) -> str | None:
    """None if the model text contains Arabic-script characters (then a template is used instead)."""
    return (
        None if s and ARABIC_SCRIPT.search(s) else s
    )  # characters of offer text (typed or read from a screenshot) that are enough to judge


RISK_ORDER = {"unknown": 0, "low": 1, "medium": 2, "high": 3}
CACHE_TTL_S = settings.LLM_CACHE_TTL_MIN * 60
# Rule flags precise enough to add to a Gemini answer when the model missed them.
MERGE_CODES = {
    "prepayment",
    "passport_request",
    "refund_promise",
    "paid_info",
    "no_contract",
    "urgency",
    "messenger_only",
}

_PROMPT_CACHE: dict[str, str] = {}
_cache: dict[str, tuple[float, Analysis]] = {}


def load_prompt(name: str) -> str:
    if name not in _PROMPT_CACHE:
        _PROMPT_CACHE[name] = (settings.PROMPTS_DIR / name).read_text(encoding="utf-8")
    return _PROMPT_CACHE[name]


@dataclass
class PipelineResult:
    analysis: Analysis
    matches: Matches
    identifiers: list[Identifier]
    legal_chunks: list[Chunk]
    fallback: bool
    embedding: np.ndarray | None
    text: str  # text that was analysed (input + text from screenshot)
    extracted_text: str | None = None
    legal_sources: list[LegalSource] = field(default_factory=list)


# ---------------------------------------------------------------- cache


def _cache_key(lang: str, text: str, image: bytes | None) -> str:
    h = hashlib.sha256(f"{lang}\x00{text}".encode())
    if image:
        h.update(hashlib.sha256(image).digest())
    return h.hexdigest()


def _cache_get(key: str) -> Analysis | None:
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < CACHE_TTL_S:
        return hit[1].model_copy(deep=True)
    _cache.pop(key, None)
    return None


def _cache_put(key: str, value: Analysis) -> None:
    if len(_cache) > 500:
        for k in sorted(_cache, key=lambda k: _cache[k][0])[:100]:
            _cache.pop(k, None)
    _cache[key] = (time.monotonic(), value.model_copy(deep=True))


def clear_cache() -> None:
    _cache.clear()


# ---------------------------------------------------------------- LLM call


def build_prompt(text: str, lang: str, chunks: list[Chunk]) -> str:
    example = legal_index.law_label("17", lang)
    # .replace (not .format): user text may contain braces.
    return (
        load_prompt("analyze.txt")
        .replace("{lang_name}", texts.LANG_NAMES[lang])
        .replace("{example_ref}", example)
        .replace("{ref_1}", legal_index.law_label("1", lang))
        .replace("{ref_17}", legal_index.law_label("17", lang))
        .replace("{ref_18}", legal_index.law_label("18", lang))
        .replace("{countries}", agreement_countries_text())
        .replace("{legal_chunks}", legal_index.format_for_prompt(chunks, lang))
        .replace("{text}", text or "(текст отсутствует, см. изображение)")
    )


async def llm_analyze(
    text: str, lang: str, chunks: list[Chunk], image: bytes | None, image_mime: str | None
) -> Analysis:
    key = _cache_key(lang, text, image)
    cached = _cache_get(key)
    if cached:
        return cached
    contents: list = [build_prompt(text, lang, chunks)]
    if image:
        contents.append(llm.image_part(image, image_mime or "image/jpeg"))
    result = await llm.generate_json(contents, Analysis, timeout=settings.LLM_IMAGE_TIMEOUT_S if image else None)
    _cache_put(key, result)
    return result


# ---------------------------------------------------------------- rules (spec 5.1 step 5)


def _country_code(value: str | None) -> str | None:
    if not value:
        return None
    v = value.strip().upper()
    return v if re.fullmatch(r"[A-Z]{2}", v) else None


def _law_ref(code: str, lang: str) -> str | None:
    art = texts.FLAG_LAW_ARTICLE.get(code)
    return legal_index.law_label(art, lang) if art else None


def merge_rule_flags(a: Analysis, text: str, lang: str, has_identifiers: bool) -> tuple[Analysis, int]:
    """Add high-confidence keyword flags that the model missed. Returns (analysis, how many added)."""
    found, _ = fallback.detect_flags(text, has_identifiers=has_identifiers)
    have = {f.code for f in a.red_flags}
    extra = []
    for code, quote in found:
        if code in MERGE_CODES and code not in have:
            have.add(code)
            title, expl = texts.flag_text(code, lang)
            extra.append(RedFlag(code=code, title=title, explanation=expl, quote=quote, legal_ref=_law_ref(code, lang)))
    if not extra:
        return a, 0
    return a.model_copy(update={"red_flags": list(a.red_flags) + extra}), len(extra)


def complaint_count(matches: Matches) -> int:
    """Strongest evidence from the DB: distinct reporters on one identifier, or number of similar reports."""
    ids = max((m.reports_count for m in matches.identifiers), default=0)
    return max(ids, len(matches.similar_reports))


@dataclass
class _Verdict:
    """Risk level and summary while the rules below adjust them."""

    risk: str
    summary: str


def _clean_flags(a: Analysis, *, lang: str, allowed: list[Chunk], used_fallback: bool) -> list[RedFlag]:
    """One flag per code, cards masked in quotes, legal refs only from passed fragments or verified articles."""
    flags: list[RedFlag] = []
    seen: set[str] = set()
    for f in a.red_flags:
        if f.code in seen and f.code != "other":
            continue
        seen.add(f.code)
        quote = mask_cards(f.quote.strip()) if f.quote and f.quote.strip() else None
        # The fallback cites only verified law articles; model references are checked against the passed fragments.
        ref = f.legal_ref if used_fallback else legal_index.validate_ref(f.legal_ref, allowed, lang)
        update = {"quote": quote[:160] if quote else None, "legal_ref": ref or _law_ref(f.code, lang)}
        if not (_readable(f.title) and _readable(f.explanation)):  # quotes may be in any script, texts not
            update["title"], update["explanation"] = texts.flag_text(f.code, lang)
        flags.append(f.model_copy(update=update))
    return flags


def _judge_input(
    v: _Verdict, *, text: str, has_image: bool, flags: list[RedFlag], used_fallback: bool, lang: str
) -> None:
    """Too little text → unknown; a readable ad without red flags → low, not unknown (the model hedges)."""
    if not has_image and len(text.strip()) < MIN_TEXT:
        v.risk, v.summary = "unknown", texts.SUMMARIES["unknown"][lang]
    elif v.risk == "unknown" and not flags and not used_fallback and len(text.strip()) >= READABLE_AD:
        v.risk, v.summary = "low", texts.SUMMARIES["low"][lang]


def _make_consistent(
    v: _Verdict, *, flags: list[RedFlag], merged: int, identifiers: list[Identifier], model_risk: str, lang: str
) -> None:
    """Risk must match the flags: 2+ flags or a merged rule flag ≥ medium; prepayment to a card → high."""
    codes = {f.code for f in flags}
    if v.risk == "low" and (len(flags) >= 2 or merged):
        v.risk = "medium"
    if "prepayment" in codes and any(i.kind == "card" for i in identifiers):
        _raise_to(v, "high")
    # A low/unknown model summary no longer fits a raised risk level.
    if RISK_ORDER[v.risk] > RISK_ORDER[model_risk] and model_risk in ("low", "unknown"):
        v.summary = texts.SUMMARIES[v.risk][lang]


def _apply_complaints(v: _Verdict, *, matches: Matches, flags: list[RedFlag], model_risk: str, lang: str) -> None:
    """COMPLAINTS_HIGH+ distinct reporters (or similar reports) → not below high; 1–2 → not below medium.
    The complaint is said first in the summary."""
    n = complaint_count(matches)
    if not n:
        return
    strong = n >= settings.COMPLAINTS_HIGH
    floor = "high" if strong else "medium"
    note = texts.MATCH_NOTE[lang] if strong else texts.MATCH_NOTE_WEAK[lang]
    if RISK_ORDER[v.risk] < RISK_ORDER[floor]:
        v.risk = floor
        if model_risk in ("low", "unknown") or not flags:
            v.summary = texts.MATCH_ADVICE[lang]
    if note not in v.summary:
        v.summary = f"{note} {v.summary}"


def _raise_to(v: _Verdict, level: str) -> None:
    if RISK_ORDER[v.risk] < RISK_ORDER[level]:
        v.risk = level


def _questions(a: Analysis, flags: list[RedFlag], lang: str) -> list[str]:
    """3–5 questions: the model's, padded with templates for the found flags."""
    questions = [q.strip() for q in a.questions if q and q.strip()][:5]
    for q in fallback.build_questions([f.code for f in flags], lang, n=5):
        if len(questions) >= 3:
            break
        if q not in questions:
            questions.append(q)
    return questions


def apply_rules(
    a: Analysis,
    *,
    lang: str,
    text: str,
    has_image: bool,
    chunks: list[Chunk],
    matches: Matches,
    identifiers: list[Identifier],
    used_fallback: bool,
) -> Analysis:
    """Deterministic rules on top of the model (or fallback) answer — the model never has the last word."""
    if a.topic == "not_job" or (used_fallback and fallback.detect_topic(text) == "not_job"):
        return _not_job(a, lang=lang, matches=matches)
    merged = 0
    if not used_fallback:
        a, merged = merge_rule_flags(a, text, lang, bool(identifiers))
    a = a.model_copy(  # model text in Arabic script is unreadable for our users → templates are used instead
        update={
            "summary": _readable(a.summary) or "",
            "suggested_reply": _readable(a.suggested_reply) or "",
            "questions": [q for q in a.questions if _readable(q)],
        }
    )
    allowed = chunks + [c for c in legal_index.core_chunks(lang) if c not in chunks]
    flags = _clean_flags(a, lang=lang, allowed=allowed, used_fallback=used_fallback)

    model_risk = a.risk_level
    v = _Verdict(risk=model_risk, summary=a.summary.strip() or texts.SUMMARIES[model_risk][lang])
    _judge_input(v, text=text, has_image=has_image, flags=flags, used_fallback=used_fallback, lang=lang)
    _make_consistent(v, flags=flags, merged=merged, identifiers=identifiers, model_risk=model_risk, lang=lang)
    _apply_complaints(v, matches=matches, flags=flags, model_risk=model_risk, lang=lang)

    codes = {f.code for f in flags}
    return a.model_copy(
        update={
            "red_flags": flags,
            "risk_level": v.risk,
            "summary": v.summary,
            "questions": _questions(a, flags, lang),
            "suggested_reply": a.suggested_reply.strip() or texts.SUGGESTED_REPLY[lang],
            "scheme_type": a.scheme_type or (fallback.guess_scheme(codes, text) if flags else None),
            "country": _country_code(a.country) or fallback.detect_country(text),
        }
    )


def _not_job(a: Analysis, *, lang: str, matches: Matches) -> Analysis:
    """Rent, sale, news…: no job-scam flags (a listing's "Предоплата" field is not a recruiter asking for money).
    Complaints in our base on its number still count."""
    summary = _readable(a.summary) if a.topic == "not_job" else None
    v = _Verdict(risk="unknown", summary=(summary or "").strip() or texts.NOT_JOB_SUMMARY[lang])
    _apply_complaints(v, matches=matches, flags=[], model_risk="unknown", lang=lang)
    return a.model_copy(
        update={
            "topic": "not_job",
            "red_flags": [],
            "risk_level": v.risk,
            "summary": v.summary,
            "questions": [],
            "suggested_reply": "",
            "scheme_type": None,
            "country": _country_code(a.country),
        }
    )


def collect_sources(a: Analysis, chunks: list[Chunk], lang: str) -> list[LegalSource]:
    pool = chunks + [c for c in legal_index.core_chunks(lang) if c not in chunks]
    by_label = {legal_index.label(c, lang): c for c in pool}
    out, seen = [], set()
    for f in a.red_flags:
        if f.legal_ref and f.legal_ref in by_label and f.legal_ref not in seen:
            seen.add(f.legal_ref)
            out.append(legal_index.to_source(by_label[f.legal_ref], lang))
    return out


# ---------------------------------------------------------------- pipeline


async def _embed_and_match(
    text: str, identifiers: list[Identifier], *, use_llm: bool, use_matches: bool
) -> tuple[np.ndarray | None, Matches]:
    """Embedding and identifier lookup run in parallel; then similar-report search."""
    emb_coro = llm.embed_one(text) if (use_llm and text) else _none()
    ids_coro = lookup_identifiers(identifiers) if use_matches else _empty()
    embedding, id_matches = await asyncio.gather(emb_coro, ids_coro)
    similar = report_index.similar(text, embedding) if use_matches else []
    return embedding, Matches(similar_reports=similar, identifiers=id_matches)


async def analyze(
    text: str | None,
    url: str | None,
    image: bytes | None,
    image_mime: str | None,
    lang: str,
    *,
    use_matches: bool = True,
    use_llm: bool = True,
) -> PipelineResult:
    raw = "\n".join(p.strip() for p in (text, url) if p and p.strip())
    # Card numbers are masked before analysis: never sent to the LLM, never quoted back.
    combined = mask_cards(raw) or ""
    short = not image and len(combined) < MIN_TEXT
    used_fallback = False
    extracted_text: str | None = None

    if image:
        # Screenshot: the LLM reads the text and analyses in one call; matching runs afterwards.
        country_guess = fallback.detect_country(combined)
        chunks = legal_index.search(combined, None, lang, country=country_guess)
        analysis: Analysis | None = None
        if use_llm:
            try:
                analysis = await llm_analyze(combined, lang, chunks, image, image_mime)
            except LLMError as exc:
                log.info("LLM failed on image check: %s", exc)
        if analysis is None:
            used_fallback = True
            analysis = fallback.analyze(combined, lang, legal_label=legal_index.law_label)
            if len(combined) < MIN_TEXT:
                analysis = analysis.model_copy(
                    update={"risk_level": "unknown", "summary": texts.SUMMARIES["unknown"][lang]}
                )
        extracted_raw = (analysis.extracted_text or "").strip() or None
        identifiers = extract("\n".join(p for p in (raw, extracted_raw) if p))
        extracted_text = mask_cards(extracted_raw)
        full = "\n".join(p for p in (combined, extracted_text) if p)
        embedding, matches = await _embed_and_match(full, identifiers, use_llm=use_llm, use_matches=use_matches)
        text_for_rules = full
    else:
        identifiers = extract(raw)
        country_guess = fallback.detect_country(combined)
        embedding, matches = await _embed_and_match(
            combined, identifiers, use_llm=use_llm and not short, use_matches=use_matches
        )
        chunks = legal_index.search(combined, embedding, lang, country=country_guess)

        analysis = None
        if short:
            analysis = Analysis(
                risk_level="unknown",
                summary=texts.SUMMARIES["unknown"][lang],
                red_flags=[],
                questions=fallback.build_questions([], lang),
                suggested_reply=texts.SUGGESTED_REPLY[lang],
            )
        elif use_llm:
            try:
                analysis = await llm_analyze(combined, lang, chunks, None, None)
            except LLMError as exc:
                log.info("LLM failed: %s", exc)
        if analysis is None:
            used_fallback = True
            analysis = fallback.analyze(
                combined, lang, has_identifiers=bool(identifiers), legal_label=legal_index.law_label
            )
        text_for_rules = combined

    analysis = apply_rules(
        analysis,
        lang=lang,
        text=text_for_rules,
        has_image=bool(image),
        chunks=chunks,
        matches=matches,
        identifiers=identifiers,
        used_fallback=used_fallback,
    )
    return PipelineResult(
        analysis=analysis,
        matches=matches,
        identifiers=identifiers,
        legal_chunks=chunks,
        fallback=used_fallback,
        embedding=embedding,
        text=text_for_rules,
        extracted_text=extracted_text,
        legal_sources=collect_sources(analysis, chunks, lang),
    )


async def _none():
    return None


async def _empty():
    return []


# ---------------------------------------------------------------- persistence


def _prefill(check_id: int, r: PipelineResult) -> ReportPrefill:
    first = lambda kind: next((i for i in r.identifiers if i.kind == kind), None)
    phone, card = first("phone"), first("card")
    handle = first("username") or first("url")
    ad = mask_cards(r.text) or None
    return ReportPrefill(
        check_id=check_id,
        scheme_type=r.analysis.scheme_type,
        country=r.analysis.country,
        phone=phone.value if phone else None,
        username_or_url=handle.value if handle else None,
        card_display=card.display if card else None,
        ad_text=ad[:5000] if ad else None,
    )


def build_result(check_id: int, created_at: str, lang: str, r: PipelineResult) -> CheckResult:
    a = r.analysis
    return CheckResult(
        check_id=check_id,
        created_at=created_at,
        lang=lang,
        risk_level=a.risk_level,
        summary=a.summary,
        red_flags=a.red_flags,
        matches=r.matches,
        questions=a.questions,
        suggested_reply=a.suggested_reply,
        scheme_type=a.scheme_type,
        country=a.country,
        extracted_text=mask_cards(r.extracted_text),
        identifiers=[
            ExtractedIdentifier(kind=i.kind, display=i.display, value=None if i.kind == "card" else i.value)
            for i in r.identifiers
        ],
        legal_sources=r.legal_sources,
        report_prefill=_prefill(check_id, r),
        fallback=r.fallback,
        topic=a.topic,
    )


async def run_check(
    *,
    text: str | None,
    url: str | None,
    image: bytes | None,
    image_mime: str | None,
    lang: str,
    source: str,
    transcript: str | None = None,
) -> CheckResult:
    """Analyse and persist. `transcript` (voice input) is returned as extracted_text."""
    r = await analyze(text, url, image, image_mime, lang)
    if transcript and not r.extracted_text:
        r.extracted_text = transcript
    created_at = utcnow()
    input_text = mask_cards("\n".join(p for p in (text, url) if p)) or None
    ids_json = json.dumps([{"kind": i.kind, "value_hash": i.value_hash, "display": i.display} for i in r.identifiers])
    async with transaction() as db:
        cur = await db.execute(
            """INSERT INTO checks (created_at, source, lang, input_text, extracted_text, risk_level, result_json,
                                   identifiers_json, embedding, fallback) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                created_at,
                source,
                lang,
                input_text,
                mask_cards(r.extracted_text),
                r.analysis.risk_level,
                "{}",
                ids_json,
                vec_to_blob(r.embedding),
                int(r.fallback),
            ),
        )
        check_id = cur.lastrowid
        result = build_result(check_id, created_at, lang, r)
        await db.execute("UPDATE checks SET result_json = ? WHERE id = ?", (result.model_dump_json(), check_id))
    return result


async def get_check(check_id: int) -> CheckResult | None:
    row = await (await get_db().execute("SELECT result_json FROM checks WHERE id = ?", (check_id,))).fetchone()
    if not row:
        return None
    return CheckResult.model_validate_json(row["result_json"])


# Re-exported for routers/tests
__all__ = ["analyze", "run_check", "get_check", "clear_cache", "IdentifierMatch", "SimilarReport"]
