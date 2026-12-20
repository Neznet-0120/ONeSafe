"""Settings loaded from .env (see .env.example).

Relative paths are resolved against the backend/ directory, not the current
working directory, so scripts and uvicorn behave the same wherever they are run.
"""

from __future__ import annotations

import hashlib
import hmac
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/
load_dotenv(BASE_DIR / ".env")


def _path(value: str) -> Path:
    p = Path(value)
    return p if p.is_absolute() else (BASE_DIR / p).resolve()


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


@dataclass
class Settings:
    GEMINI_API_KEY: str = field(default_factory=lambda: _env("GEMINI_API_KEY"))
    GEMINI_API_KEY_BACKUP: str = field(default_factory=lambda: _env("GEMINI_API_KEY_BACKUP"))
    LLM_MODEL: str = field(default_factory=lambda: _env("LLM_MODEL", "gemini-3.5-flash-lite"))
    # Comma-separated fallback chain, tried in order (e.g. "gemini-3.5-flash-lite,gemini-3.5-flash").
    # Empty = just LLM_MODEL.
    LLM_MODELS: list[str] = field(
        default_factory=lambda: [
            m.strip()
            for m in (_env("LLM_MODELS") or _env("LLM_MODEL", "gemini-3.5-flash-lite")).split(",")
            if m.strip()
        ]
    )
    # How long an identical check reuses the previous analysis (keeps a demo stable).
    LLM_CACHE_TTL_MIN: int = field(default_factory=lambda: int(_env("LLM_CACHE_TTL_MIN", "30")))
    EMBED_MODEL: str = field(default_factory=lambda: _env("EMBED_MODEL", "gemini-embedding-001"))
    EMBED_DIM: int = field(default_factory=lambda: int(_env("EMBED_DIM", "768")))
    LLM_TIMEOUT_S: float = field(default_factory=lambda: float(_env("LLM_TIMEOUT_S", "20")))
    # Screenshots take Gemini noticeably longer (reading + analysis in one call).
    LLM_IMAGE_TIMEOUT_S: float = field(default_factory=lambda: float(_env("LLM_IMAGE_TIMEOUT_S", "40")))
    # Empty = model default. 0 disables "thinking" on Gemini 2.5 Flash (much faster answers).
    LLM_THINKING_BUDGET: int | None = field(
        default_factory=lambda: int(_env("LLM_THINKING_BUDGET")) if _env("LLM_THINKING_BUDGET") else None
    )
    LLM_DISABLED: bool = field(default_factory=lambda: _bool(os.getenv("LLM_DISABLED")))

    DB_PATH: Path = field(default_factory=lambda: _path(_env("DB_PATH", "./onesafe.db")))
    ADMIN_PASSWORD: str = field(default_factory=lambda: _env("ADMIN_PASSWORD", "change-me"))
    ADMIN_TOKEN_TTL_H: int = field(default_factory=lambda: int(_env("ADMIN_TOKEN_TTL_H", "12")))
    HASH_SALT: str = field(default_factory=lambda: _env("HASH_SALT", "dev-salt-change-me"))

    SIMILARITY_THRESHOLD: float = field(default_factory=lambda: float(_env("SIMILARITY_THRESHOLD", "0.92")))
    LEXICAL_THRESHOLD: float = field(default_factory=lambda: float(_env("LEXICAL_THRESHOLD", "0.55")))

    FRONTEND_DIR: Path = field(default_factory=lambda: _path(_env("FRONTEND_DIR", "../frontend")))
    PITCH_DIR: Path = field(default_factory=lambda: _path(_env("PITCH_DIR", "../presentation")))
    CORS_ORIGINS: list[str] = field(
        default_factory=lambda: [
            o.strip() for o in _env("CORS_ORIGINS", "http://localhost:5500").split(",") if o.strip()
        ]
    )

    # Distinct reporters (device or IP) on one identifier needed for "high"; fewer -> "medium".
    COMPLAINTS_HIGH: int = field(default_factory=lambda: int(_env("COMPLAINTS_HIGH", "3")))
    # Max complaints accepted from one IP per 24 h.
    REPORTS_PER_IP_DAY: int = field(default_factory=lambda: int(_env("REPORTS_PER_IP_DAY", "5")))

    # Pre-payment check: how many OTHER people looked up one number within LOOKUPS_WINDOW_DAYS before we warn
    # ("one card is being sent to many people"). Lookups are kept only as HMAC and deleted after LOOKUPS_KEEP_DAYS.
    LOOKUPS_ALERT: int = field(default_factory=lambda: int(_env("LOOKUPS_ALERT", "5")))
    LOOKUPS_WINDOW_DAYS: int = field(default_factory=lambda: int(_env("LOOKUPS_WINDOW_DAYS", "7")))
    LOOKUPS_KEEP_DAYS: int = field(default_factory=lambda: int(_env("LOOKUPS_KEEP_DAYS", "30")))
    # Licensed recruitment agencies (official list; empty until loaded with scripts/load_agencies.py).
    # Internet check: Google Search through Gemini, domain age (RDAP / WHOIS), Telegram page, Safe Browsing.
    WEB_CHECK_ENABLED: bool = field(default_factory=lambda: _env("WEB_CHECK_ENABLED", "1") not in ("0", "false", ""))
    WEB_CHECK_TIMEOUT_S: float = field(default_factory=lambda: float(_env("WEB_CHECK_TIMEOUT_S", "40")))
    SAFE_BROWSING_KEY: str = field(default_factory=lambda: _env("SAFE_BROWSING_KEY", ""))
    # Web search: Tavily (free 1000 searches / month) + Gemini reads the results; without the key — Gemini's own
    # Google Search grounding (works only on a paid Gemini plan).
    TAVILY_API_KEY: str = field(default_factory=lambda: _env("TAVILY_API_KEY", ""))
    # Searches per check (1 Tavily credit each): the web, social networks, reviews/registries — main subject first.
    WEB_MAX_SEARCHES: int = field(default_factory=lambda: int(_env("WEB_MAX_SEARCHES", "5")))
    AGENCIES_PATH: Path = field(default_factory=lambda: _path(_env("AGENCIES_PATH", "./data/agencies.json")))
    # Partner API for banks / authorities: "name:key,name2:key2". Empty = partner API off.
    PARTNER_KEYS: dict[str, str] = field(
        default_factory=lambda: {
            k.strip(): name.strip()
            for name, _, k in (p.partition(":") for p in _env("PARTNER_KEYS").split(","))
            if name.strip() and len(k.strip()) >= 16
        }
    )

    RATE_LIMIT_PER_MIN: int = field(default_factory=lambda: int(_env("RATE_LIMIT_PER_MIN", "20")))
    TRUST_PROXY: bool = field(default_factory=lambda: _bool(os.getenv("TRUST_PROXY"), True))
    TZ_OFFSET_HOURS: int = field(default_factory=lambda: int(_env("TZ_OFFSET_HOURS", "5")))  # Asia/Dushanbe

    # Telegram bot (python -m bot). The bot calls this API; BOT_API_KEY lets the API tell bot users
    # apart (rate limits, complaint counting). Empty = derived from HASH_SALT (both read this .env).
    TELEGRAM_BOT_TOKEN: str = field(default_factory=lambda: _env("TELEGRAM_BOT_TOKEN"))
    BOT_BACKEND_URL: str = field(default_factory=lambda: _env("BOT_BACKEND_URL", "http://localhost:8000"))
    BOT_API_KEY: str = field(default_factory=lambda: _env("BOT_API_KEY"))
    BOT_STATE_PATH: Path = field(default_factory=lambda: _path(_env("BOT_STATE_PATH", "./bot_state.json")))

    MAX_IMAGE_BYTES: int = 5 * 1024 * 1024
    MAX_AUDIO_BYTES: int = 10 * 1024 * 1024

    DATA_DIR: Path = BASE_DIR / "data"
    PROMPTS_DIR: Path = BASE_DIR / "app" / "prompts"

    def __post_init__(self) -> None:
        if not self.BOT_API_KEY:
            self.BOT_API_KEY = hmac.new(self.HASH_SALT.encode(), b"onesafe-bot-api", hashlib.sha256).hexdigest()

    def insecure_defaults(self) -> list[str]:
        """Secrets still at their example values (logged at startup; never exposed over HTTP)."""
        out = []
        if self.ADMIN_PASSWORD in ("", "change-me"):
            out.append("ADMIN_PASSWORD")
        if self.HASH_SALT in ("", "dev-salt-change-me", "random-long-string"):
            out.append("HASH_SALT")
        return out

    @property
    def llm_enabled(self) -> bool:
        return bool(self.GEMINI_API_KEY) and not self.LLM_DISABLED


settings = Settings()
