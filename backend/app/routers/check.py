"""/api/check, /api/checks/{id}, /share-target, /api/voice."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import RedirectResponse
from starlette.datastructures import UploadFile as StarletteUpload

from app.config import settings
from app.deps import client_ip, limiter, norm_lang, rate_limit, read_audio, read_image
from app.errors import ApiError
from app.schemas import CheckResult, WebCheck
from app.services import webcheck
from app.services.analyzer import get_check, run_check
from app.services.llm import LLMError, llm

log = logging.getLogger("onesafe.check")
router = APIRouter(tags=["check"])

MAX_TEXT = 8000


def _clip(v: str | None, n: int) -> str | None:
    v = (v or "").strip()
    return v[:n] if v else None


@router.post(
    "/api/check",
    response_model=CheckResult,
    dependencies=[Depends(rate_limit("check"))],
    summary="Check a job offer (text / link / screenshot)",
)
async def check(
    request: Request,
    text: str | None = Form(None),
    url: str | None = Form(None),
    lang: str | None = Form(None),
    image: UploadFile | None = File(None),
):
    lang = norm_lang(lang or request.query_params.get("lang") or request.cookies.get("lang"))
    text, url = _clip(text, MAX_TEXT), _clip(url, 2000)
    img, mime = await read_image(image, lang)
    if not (text or url or img):
        raise ApiError(400, "bad_request", lang=lang, message_key="empty_input")
    result = await run_check(text=text, url=url, image=img, image_mime=mime, lang=lang, source="app")
    request.state.fallback = result.fallback
    return result


@router.get("/api/checks/{check_id}", response_model=CheckResult, summary="Get a saved check result")
async def get_check_result(check_id: int):
    result = await get_check(check_id)
    if result is None:
        raise ApiError(404, "not_found")
    return result


@router.post(
    "/api/checks/{check_id}/web",
    response_model=WebCheck,
    dependencies=[Depends(rate_limit("web", 10))],
    summary="Internet check of a saved check: Google search, site age, Telegram page (cached per check and language)",
)
async def web_check(request: Request, check_id: int, lang: str | None = Query(None)):
    lang = norm_lang(lang or request.cookies.get("lang"))
    if not settings.WEB_CHECK_ENABLED:
        raise ApiError(503, "ai_unavailable", lang=lang)
    result = await webcheck.get_or_run(check_id, lang)
    if result is None:
        raise ApiError(404, "not_found", lang=lang)
    return result


@router.post(
    "/share-target",
    include_in_schema=True,
    status_code=303,
    tags=["check"],
    summary="Android Web Share Target (multipart: title, text, url, image|files) → 303 redirect",
)
async def share_target(request: Request):
    """Never returns 500: any problem redirects to the check screen with ?error=1."""
    lang = norm_lang(request.cookies.get("lang"), default="tg")
    try:
        if not limiter.check("check", client_ip(request), settings.RATE_LIMIT_PER_MIN):
            return RedirectResponse("/#/check?error=rate_limited", status_code=303)
        form = await request.form()
        parts = [str(form.get(k) or "").strip() for k in ("title", "text", "url")]
        text = _clip("\n".join(p for p in parts if p), MAX_TEXT)
        upload = None
        for key in ("image", "files", "file", "media"):
            for item in form.getlist(key):
                if isinstance(item, StarletteUpload) and item.filename is not None:
                    upload = item
                    break
            if upload:
                break
        img, mime = await read_image(upload, lang) if upload else (None, None)
        if not (text or img):
            return RedirectResponse("/#/check?error=1", status_code=303)
        result = await run_check(text=text, url=None, image=img, image_mime=mime, lang=lang, source="share")
        request.state.fallback = result.fallback
        return RedirectResponse(f"/#/result/{result.check_id}", status_code=303)
    except Exception:
        log.exception("share-target failed")
        return RedirectResponse("/#/check?error=1", status_code=303)


@router.post(
    "/api/voice",
    response_model=CheckResult,
    dependencies=[Depends(rate_limit("check"))],
    summary="Voice message → text → check",
)
async def voice(request: Request, audio: UploadFile = File(...), lang: str | None = Form(None)):
    lang = norm_lang(lang or request.query_params.get("lang") or request.cookies.get("lang"))
    data, mime = await read_audio(audio, lang)
    if not llm.available:
        raise ApiError(503, "ai_unavailable", lang=lang)
    try:
        transcript = await llm.generate_text(
            [
                "Transcribe this voice message verbatim in its original language (Tajik, Russian or other). "
                "Return only the transcript text, nothing else.",
                llm.image_part(data, mime),  # Part.from_bytes works for any media type
            ]
        )
    except LLMError as exc:
        raise ApiError(503, "ai_unavailable", lang=lang) from exc
    transcript = _clip(transcript, MAX_TEXT)
    if not transcript:
        raise ApiError(400, "bad_request", lang=lang, message_key="empty_input")
    result = await run_check(
        text=transcript, url=None, image=None, image_mime=None, lang=lang, source="voice", transcript=transcript
    )
    request.state.fallback = result.fallback
    return result
