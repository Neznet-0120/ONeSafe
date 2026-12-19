"""Scam-recruiter simulator endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from app.deps import norm_lang, rate_limit
from app.schemas import SimMessageIn, SimScenario, SimStart, SimStartOut, SimTurn
from app.services import simulator

router = APIRouter(prefix="/api/sim", tags=["simulator"])


@router.get("/scenarios", response_model=list[SimScenario], summary="List simulator scenarios")
async def scenarios(request: Request, lang: str | None = Query(None)):
    return simulator.list_scenarios(norm_lang(lang or request.cookies.get("lang")))


@router.post(
    "/start",
    response_model=SimStartOut,
    dependencies=[Depends(rate_limit("sim", 30))],
    summary="Start a session: returns the recruiter's first message (no LLM call)",
)
async def start(body: SimStart):
    return await simulator.start(body.scenario_id, body.lang)


@router.post(
    "/{session_id}/message",
    response_model=SimTurn,
    dependencies=[Depends(rate_limit("sim", 30))],
    summary="Send a user message: recruiter reply, or the final result when finished",
)
async def message(session_id: str, body: SimMessageIn, request: Request):
    turn = await simulator.message(session_id, body.text)
    request.state.fallback = turn.fallback
    return turn
