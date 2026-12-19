"""ONeSafe API: app factory, middlewares, routers, static frontend (mounted LAST)."""

from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.db import blob_to_vec, close_db, get_db, init_db, vec_to_blob
from app.errors import error_response, install_error_handlers, msg, request_lang
from app.routers import admin, check, countries, reports, sim
from app.schemas import Health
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
        rows = await (await db.execute(f"SELECT id, {col} AS t, embedding FROM {table} WHERE {col} IS NOT NULL")).fetchall()
        todo = [r for r in rows if (v := blob_to_vec(r["embedding"])) is None or v.shape[0] != settings.EMBED_DIM]
        if not todo:
            continue
        log.info("Backfilling %d embeddings in %s", len(todo), table)
        try:
            vecs = await llm.embed([r["t"] for r in todo])
        except LLMError as exc:
            log.warning("Backfill of %s failed: %s", table, exc)
            return
        await db.executemany(f"UPDATE {table} SET embedding = ? WHERE id = ?",
                             [(vec_to_blob(v), r["id"]) for r, v in zip(todo, vecs)])
        await db.commit()
    await report_index.load()
    await legal_index.load()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db(settings.DB_PATH)
    await report_index.load()
    await legal_index.load()
    log.info("LLM %s (model=%s, embeddings=%s)", "enabled" if llm.enabled else "DISABLED — rule-based fallback only",
             ",".join(settings.LLM_MODELS), settings.EMBED_MODEL)
    task = asyncio.create_task(backfill_embeddings())
    yield
    task.cancel()
    await close_db()


app = FastAPI(
    title="ONeSafe API",
    version="1.0.0",
    description="Protection from fake job offers and fraudulent intermediaries. "
                "All errors use the format {\"error\": {\"code\", \"message\"}}. Contract: backend/API_CONTRACT.md",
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
        log.info("%s %s %d %.0fms%s", request.method, request.url.path, response.status_code,
                 (time.perf_counter() - start) * 1000, "" if fb is None else f" fallback={'yes' if fb else 'no'}")
    return response


@app.get("/api/health", response_model=Health, tags=["system"])
async def health():
    return Health(ok=True, llm_enabled=llm.enabled)


app.include_router(check.router)
app.include_router(reports.router)
app.include_router(sim.router)
app.include_router(countries.router)
app.include_router(admin.router)

# Static frontend — ONLY at the very end, otherwise it would swallow /api and /share-target.
if settings.FRONTEND_DIR.is_dir() and (settings.FRONTEND_DIR / "index.html").exists():
    app.mount("/", StaticFiles(directory=settings.FRONTEND_DIR, html=True), name="frontend")
else:
    log.info("Frontend not found at %s — serving API only", settings.FRONTEND_DIR)
