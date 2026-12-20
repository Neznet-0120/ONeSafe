"""Conversation for the bot and the app: talk like a person, hand job offers and numbers over to the checks."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.config import settings
from app.deps import client_ip, limiter, rate_limit
from app.errors import ApiError
from app.routers.reports import reporter_hashes
from app.schemas import ChatIn, ChatOut
from app.services import chat, paycheck
from app.services.analyzer import run_check
from app.services.hashing import classify

router = APIRouter(tags=["chat"])

MAX_AD = 8000


@router.post(
    "/api/chat",
    response_model=ChatOut,
    dependencies=[Depends(rate_limit("chat", 30))],
    summary="One conversational turn: a reply; with run_check also the check / number result",
)
async def chat_turn(body: ChatIn, request: Request):
    if body.messages[-1].role != "user" or not body.messages[-1].text.strip():
        raise ApiError(400, "bad_request", lang=body.lang)
    out = await chat.reply(body.messages, body.lang)
    request.state.fallback = out.fallback
    if not body.run_check:
        return out

    if out.intent == "number":
        ident = classify(out.value or "")
        if ident is None:  # did not parse after all: check it as text
            out = out.model_copy(update={"intent": "check", "ad_text": out.value, "value": None})
        else:
            if not limiter.check("identifier", client_ip(request), 60):
                raise ApiError(429, "rate_limited", lang=body.lang)
            reporter, _ = reporter_hashes(request)
            info = await paycheck.identifier_report(ident, body.lang, reporter_hash=reporter)
            return out.model_copy(update={"number": info, "reply": chat.TEMPLATES["number_checked"][out.reply_lang]})

    if out.intent == "check":
        if not limiter.check("check", client_ip(request), settings.RATE_LIMIT_PER_MIN):
            raise ApiError(429, "rate_limited", lang=body.lang)
        text = (out.ad_text or body.messages[-1].text).strip()[:MAX_AD]
        result = await run_check(text=text, url=None, image=None, image_mime=None, lang=body.lang, source="app")
        request.state.fallback = result.fallback
        return out.model_copy(update={"check": result, "reply": chat.TEMPLATES["checked"][out.reply_lang]})
    return out
