"""SQLite via aiosqlite. One shared connection per process (aiosqlite serializes
calls on its own thread), WAL mode so scripts can run while the server is up.

Writes go through `transaction()`: requests share the connection, so without it two
requests' statements could interleave between awaits and one could commit (or roll
back) the other's half-done work."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

import aiosqlite
import numpy as np

SCHEMA = """
CREATE TABLE IF NOT EXISTS checks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    source TEXT NOT NULL,              -- app / share / email / voice / seed
    lang TEXT NOT NULL,
    input_text TEXT,                   -- card numbers masked before storing
    extracted_text TEXT,
    risk_level TEXT NOT NULL,
    result_json TEXT NOT NULL,         -- ready response per contract 4.1
    identifiers_json TEXT,             -- [{kind, value_hash, display}] (no raw cards)
    embedding BLOB,
    fallback INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_checks_created ON checks(created_at);

CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    check_id INTEGER REFERENCES checks(id),
    scheme_type TEXT NOT NULL,
    country TEXT,
    channel TEXT NOT NULL,
    ad_text TEXT,
    embedding BLOB,
    lang TEXT,
    seeded INTEGER NOT NULL DEFAULT 0,
    reporter_hash TEXT,   -- HMAC of device id (X-Device-Id) or IP: complaints are counted per reporter
    ip_hash TEXT          -- HMAC of IP: daily per-IP cap
);
CREATE INDEX IF NOT EXISTS idx_reports_created ON reports(created_at);

CREATE TABLE IF NOT EXISTS identifiers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id INTEGER NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,                -- phone / card / username / url
    value_hash TEXT NOT NULL,
    display TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_identifiers_hash ON identifiers(value_hash);

-- Pre-payment lookups of one number by different people ("one card sent to many"). HMAC only, purged after
-- LOOKUPS_KEEP_DAYS. Partner (bank) lookups are not recorded.
CREATE TABLE IF NOT EXISTS identifier_lookups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    value_hash TEXT NOT NULL,
    reporter_hash TEXT NOT NULL,
    seeded INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_lookups_hash ON identifier_lookups(value_hash, created_at);
CREATE INDEX IF NOT EXISTS idx_lookups_created ON identifier_lookups(created_at);
CREATE INDEX IF NOT EXISTS idx_identifiers_report ON identifiers(report_id);

-- Internet check of a saved check (web search, domain age, Telegram page). Cached; one row per check.
CREATE TABLE IF NOT EXISTS web_checks (
    check_id INTEGER NOT NULL REFERENCES checks(id),
    lang TEXT NOT NULL,
    created_at TEXT NOT NULL,
    result_json TEXT NOT NULL,
    PRIMARY KEY (check_id, lang)
);

CREATE TABLE IF NOT EXISTS legal_chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_key TEXT NOT NULL,             -- law / agreement id, used for labels
    doc_title TEXT NOT NULL,
    country TEXT,                      -- NULL for the national law
    article TEXT,                      -- "17" / "7" / "¶3"
    lang TEXT NOT NULL,
    text TEXT NOT NULL,
    embedding BLOB
);

CREATE TABLE IF NOT EXISTS sim_sessions (
    id TEXT PRIMARY KEY,
    scenario_id TEXT NOT NULL,
    lang TEXT NOT NULL,
    messages_json TEXT NOT NULL,
    finished INTEGER NOT NULL DEFAULT 0,
    score INTEGER,
    result_json TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS admin_tokens (
    token TEXT PRIMARY KEY,
    created_at TEXT NOT NULL
);
"""

_conn: aiosqlite.Connection | None = None
_write_lock = asyncio.Lock()


def utcnow() -> str:
    return datetime.now(UTC).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


async def connect(path: Path) -> aiosqlite.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = await aiosqlite.connect(path)
    conn.row_factory = aiosqlite.Row
    await conn.execute("PRAGMA journal_mode=WAL")
    await conn.execute("PRAGMA foreign_keys=ON")
    await conn.execute("PRAGMA busy_timeout=5000")  # wait for a script (seed.py) instead of failing
    await conn.executescript(SCHEMA)
    await _migrate(conn)
    await conn.commit()
    return conn


async def _migrate(conn: aiosqlite.Connection) -> None:
    """Add columns introduced after the first release to an existing onesafe.db."""
    cols = {r[1] for r in await (await conn.execute("PRAGMA table_info(reports)")).fetchall()}
    for col in ("reporter_hash", "ip_hash"):
        if col not in cols:
            await conn.execute(f"ALTER TABLE reports ADD COLUMN {col} TEXT")
    await conn.execute("CREATE INDEX IF NOT EXISTS idx_reports_ip ON reports(ip_hash, created_at)")


async def init_db(path: Path) -> aiosqlite.Connection:
    global _conn
    if _conn is None:
        _conn = await connect(path)
    return _conn


async def close_db() -> None:
    global _conn
    if _conn is not None:
        await _conn.close()
        _conn = None


@asynccontextmanager
async def transaction() -> AsyncIterator[aiosqlite.Connection]:
    """One write unit: exclusive, committed on success, rolled back on any error."""
    db = get_db()
    async with _write_lock:
        try:
            yield db
        except BaseException:
            await db.rollback()
            raise
        await db.commit()


def get_db() -> aiosqlite.Connection:
    if _conn is None:
        raise RuntimeError("Database is not initialised")
    return _conn


def vec_to_blob(vec: np.ndarray | list[float] | None) -> bytes | None:
    if vec is None:
        return None
    return np.asarray(vec, dtype=np.float32).tobytes()


def blob_to_vec(blob: bytes | None) -> np.ndarray | None:
    if not blob:
        return None
    return np.frombuffer(blob, dtype=np.float32)
