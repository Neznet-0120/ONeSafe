"""ONeSafe API: app factory, middlewares, routers, static frontend (mounted LAST)."""

from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.db import blob_to_vec, close_db, get_db, init_db, transaction, vec_to_blob
from app.errors import error_response, install_error_handlers, msg, request_lang
from app.routers import admin, chat, check, countries, pay, reports, sim
from app.schemas import Health
from app.services import agencies
from app.services.legal import legal_index
from app.services.llm import LLMError, llm
from app.services.matcher import report_index

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("onesafe")

MAX_BODY = 12 * 1024 * 1024


async def backfill_embeddings() -> None:
    """Embed reports/legal chunks stored without vectors (e.g. seeded offline). Best-effort."""
    if not llm.available:
        return
    db = get_db()
    for table, col in (("reports", "ad_text"), ("legal_chunks", "text")):
        rows = await (
            await db.execute(f"SELECT id, {col} AS t, embedding FROM {table} WHERE {col} IS NOT NULL")
        ).fetchall()
        todo = [r for r in rows if (v := blob_to_vec(r["embedding"])) is None or v.shape[0] != settings.EMBED_DIM]
        if not todo:
            continue
        log.info("Backfilling %d embeddings in %s", len(todo), table)
        try:
            vecs = await llm.embed([r["t"] for r in todo])
        except LLMError as exc:
            log.warning("Backfill of %s failed: %s", table, exc)
            return
        async with transaction() as tx:
            await tx.executemany(
                f"UPDATE {table} SET embedding = ? WHERE id = ?",
                [(vec_to_blob(v), r["id"]) for r, v in zip(todo, vecs, strict=True)],
            )
    await report_index.load()
    await legal_index.load()
    agencies.reload()


@asynccontextmanager
async def lifespan(app: FastAPI):
    for name in settings.insecure_defaults():
        log.warning(
            "SECURITY: %s in .env is still the example value — change it before deploying "
            "(changing HASH_SALT later invalidates stored hashes: re-run scripts/seed.py).",
            name,
        )
    await init_db(settings.DB_PATH)
    await report_index.load()
    await legal_index.load()
    if not legal_index.chunks:
        log.warning("Legal base is EMPTY: legal references and RAG are off. Run: python scripts/load_legal.py")
    log.info(
        "LLM %s (model=%s, embeddings=%s)",
        "enabled" if llm.enabled else "DISABLED — rule-based fallback only",
        ",".join(settings.LLM_MODELS),
        settings.EMBED_MODEL,
    )
    task = asyncio.create_task(backfill_embeddings())
    yield
    task.cancel()
    await close_db()


app = FastAPI(
    title="ONeSafe API",
    version="1.0.0",
    description="Protection from fake job offers and fraudulent intermediaries. "
    'All errors use the format {"error": {"code", "message"}}. Contract: backend/API_CONTRACT.md',
    lifespan=lifespan,
)
install_error_handlers(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_and_limit(request: Request, call_next):
    """Reject oversized bodies early; log method, path, status, time, fallback (never message texts)."""
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > MAX_BODY:
        return error_response(413, "too_large", msg("too_large", request_lang(request)))
    start = time.perf_counter()
    response = await call_next(request)
    if request.url.path.startswith(("/api", "/share-target")):
        fb = getattr(request.state, "fallback", None)
        log.info(
            "%s %s %d %.0fms%s",
            request.method,
            request.url.path,
            response.status_code,
            (time.perf_counter() - start) * 1000,
            "" if fb is None else f" fallback={'yes' if fb else 'no'}",
        )
    return response


@app.get("/api/health", response_model=Health, tags=["system"])
async def health():
    """Liveness + readiness: the database answers, the legal base is loaded, and the AI state."""
    try:
        await (await get_db().execute("SELECT 1")).fetchone()
        db_ok = True
    except Exception:  # health must answer even when the database does not
        log.exception("Health: database check failed")
        db_ok = False
    last_ok = datetime.fromtimestamp(llm.last_ok_at, UTC).strftime("%Y-%m-%dT%H:%M:%SZ") if llm.last_ok_at else None
    return Health(
        ok=db_ok and bool(legal_index.chunks),
        llm_enabled=llm.enabled,
        db=db_ok,
        legal_chunks=len(legal_index.chunks),
        reports_indexed=len(report_index.meta),
        llm_state=llm.state,
        llm_models=settings.LLM_MODELS,
        last_llm_ok_at=last_ok,
    )


app.include_router(check.router)
app.include_router(reports.router)
app.include_router(pay.router)
app.include_router(sim.router)
app.include_router(chat.router)
app.include_router(countries.router)
app.include_router(admin.router)

# Pitch deck for the jury, a single static page at /pitch/ (before the catch-all frontend mount).
if (settings.PITCH_DIR / "index.html").exists():

    @app.get("/pitch", include_in_schema=False)
    async def pitch_redirect() -> RedirectResponse:
        return RedirectResponse("/pitch/", status_code=308)

    app.mount("/pitch", StaticFiles(directory=settings.PITCH_DIR, html=True), name="pitch")

# Static frontend — ONLY at the very end, otherwise it would swallow /api and /share-target.
if settings.FRONTEND_DIR.is_dir() and (settings.FRONTEND_DIR / "index.html").exists():
    app.mount("/", StaticFiles(directory=settings.FRONTEND_DIR, html=True), name="frontend")
else:
    log.info("Frontend not found at %s — serving API only", settings.FRONTEND_DIR)
