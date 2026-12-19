"""Shared request helpers: client IP, rate limiting, uploads, language, admin auth."""

from __future__ import annotations

import hmac
import re
import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta

from fastapi import Request, UploadFile

from app.config import settings
from app.db import get_db, transaction
from app.errors import ApiError

LANGS = ("tg", "ru", "en")


def norm_lang(value: str | None, default: str = "tg") -> str:
    v = (value or "").strip().lower()[:2]
    return v if v in LANGS else default


CLIENT_ID_RE = re.compile(r"[A-Za-z0-9_-]{8,64}")


def bot_client(request: Request) -> str | None:
    """Our Telegram bot calls the API from one host; with the shared BOT_API_KEY it names the end user
    (X-Client-Id, an HMAC of the Telegram user id) so limits and complaints are per person."""
    key, cid = request.headers.get("x-bot-key"), request.headers.get("x-client-id")
    if key and cid and hmac.compare_digest(key, settings.BOT_API_KEY) and CLIENT_ID_RE.fullmatch(cid):
        return cid
    return None


def client_ip(request: Request) -> str:
    if cid := bot_client(request):
        return f"bot:{cid}"
    if settings.TRUST_PROXY:  # behind ngrok / Cloudflare Tunnel all requests come from the tunnel
        for header in ("cf-connecting-ip", "x-real-ip"):
            if request.headers.get(header):
                return request.headers[header].strip()
        fwd = request.headers.get("x-forwarded-for")
        if fwd:
            return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


class RateLimiter:
    """Sliding window per (bucket, ip), in memory."""

    def __init__(self) -> None:
        self.hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def check(self, bucket: str, ip: str, limit: int, window_s: float = 60.0) -> bool:
        now = time.monotonic()
        q = self.hits[(bucket, ip)]
        while q and now - q[0] > window_s:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        if len(self.hits) > 10_000:  # crude memory guard
            self.hits = defaultdict(deque, {k: v for k, v in self.hits.items() if v})
        return True

    def reset(self) -> None:
        self.hits.clear()


limiter = RateLimiter()


def rate_limit(bucket: str, limit: int | None = None):
    async def dep(request: Request) -> None:
        if not limiter.check(bucket, client_ip(request), limit or settings.RATE_LIMIT_PER_MIN):
            raise ApiError(429, "rate_limited")

    return dep


IMAGE_SIGNATURES = (
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
)


def sniff_image(data: bytes) -> str | None:
    for sig, mime in IMAGE_SIGNATURES:
        if data.startswith(sig):
            return mime
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[4:12] in (b"ftypheic", b"ftypheix", b"ftypmif1", b"ftyphevc"):
        return "image/heic"
    return None


async def read_limited(f: UploadFile, max_bytes: int, lang: str) -> bytes:
    data = await f.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ApiError(413, "too_large", lang=lang)
    return data


async def read_image(f: UploadFile | None, lang: str) -> tuple[bytes | None, str | None]:
    if f is None:
        return None, None
    data = await read_limited(f, settings.MAX_IMAGE_BYTES, lang)
    if not data:
        return None, None
    mime = sniff_image(data)
    if not mime:
        raise ApiError(400, "bad_request", lang=lang, message_key="unsupported_file")
    return data, mime


AUDIO_MIMES = {
    "audio/ogg",
    "audio/opus",
    "audio/mpeg",
    "audio/mp3",
    "audio/mp4",
    "audio/m4a",
    "audio/x-m4a",
    "audio/aac",
    "audio/wav",
    "audio/x-wav",
    "audio/webm",
    "video/webm",
    "audio/flac",
    "audio/amr",
}


async def read_audio(f: UploadFile | None, lang: str) -> tuple[bytes, str]:
    if f is None:
        raise ApiError(400, "bad_request", lang=lang)
    data = await read_limited(f, settings.MAX_AUDIO_BYTES, lang)
    if not data:
        raise ApiError(400, "bad_request", lang=lang)
    mime = (f.content_type or "").split(";")[0].strip().lower()
    if data[:4] == b"OggS":
        mime = "audio/ogg"
    elif data[:4] == b"\x1aE\xdf\xa3":
        mime = "audio/webm"
    elif data[:3] == b"ID3" or data[:2] == b"\xff\xfb":
        mime = "audio/mpeg"
    elif data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        mime = "audio/wav"
    elif data[4:8] == b"ftyp":
        mime = "audio/mp4"
    if mime not in AUDIO_MIMES:
        raise ApiError(400, "bad_request", lang=lang, message_key="unsupported_file")
    return data, mime


# ---------------------------------------------------------------- admin auth


async def require_admin(request: Request) -> str:
    auth = request.headers.get("authorization", "")
    token = auth[7:].strip() if auth.lower().startswith("bearer ") else request.query_params.get("token", "")
    if not token:
        raise ApiError(401, "unauthorized")
    row = await (await get_db().execute("SELECT created_at FROM admin_tokens WHERE token = ?", (token,))).fetchone()
    if not row:
        raise ApiError(401, "unauthorized")
    created = datetime.strptime(row["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    if datetime.now(UTC) - created > timedelta(hours=settings.ADMIN_TOKEN_TTL_H):
        async with transaction() as db:
            await db.execute("DELETE FROM admin_tokens WHERE token = ?", (token,))
        raise ApiError(401, "unauthorized")
    return token
