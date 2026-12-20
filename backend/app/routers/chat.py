"""Conversation for the Telegram bot: talk like a person, hand job offers over to the check."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.deps import rate_limit
from app.errors import ApiError
from app.schemas import ChatIn, ChatOut
from app.services import chat

router = APIRouter(tags=["chat"])


@router.post(
    "/api/chat",
    response_model=ChatOut,
    dependencies=[Depends(rate_limit("chat", 30))],
    summary="One conversational turn: a reply, or intent=check with the job offer text to analyse",
)
async def chat_turn(body: ChatIn, request: Request):
    if body.messages[-1].role != "user":
        raise ApiError(400, "bad_request", lang=body.lang)
    out = await chat.reply(body.messages, body.lang)
    request.state.fallback = out.fallback
    return out
