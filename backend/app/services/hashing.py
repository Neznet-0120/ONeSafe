"""Normalization and keyed hashing of identifiers (phones, cards, usernames, links).

All values are stored only as HMAC-SHA256(HASH_SALT, "kind:value"), so the DB
never contains a raw card number (or a raw phone/username) — lookups work by
hashing the query the same way. `display` is a masked, human-readable form.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from dataclasses import dataclass

from app.config import settings

TG_LINK_RE = re.compile(r"^(?:t\.me|telegram\.me|telegram\.dog)/(?:s/)?([A-Za-z0-9_]{4,32})/?$", re.I)


@dataclass(frozen=True)
class Identifier:
    kind: str  # phone / card / username / url
    value: str  # normalized value (for cards: never persisted or returned)
    value_hash: str
    display: str


def keyed_hash(kind: str, value: str) -> str:
    return hmac.new(settings.HASH_SALT.encode(), f"{kind}:{value}".encode(), hashlib.sha256).hexdigest()


def digits(value: str) -> str:
    return re.sub(r"\D", "", value or "")


def normalize_phone(raw: str) -> str | None:
    d = digits(raw)
    if len(d) == 11 and d.startswith("8"):  # Russian domestic 8XXXXXXXXXX
        d = "7" + d[1:]
    if len(d) == 9:  # Tajik local number
        d = "992" + d
    if not 10 <= len(d) <= 13:
        return None
    return d


COUNTRY_CODES = (
    "992",
    "998",
    "996",
    "993",
    "994",
    "995",
    "971",
    "974",
    "965",
    "375",
    "82",
    "81",
    "86",
    "90",
    "91",
    "98",
    "49",
    "32",
    "7",
)


def phone_display(norm: str) -> str:
    cc = next((c for c in COUNTRY_CODES if norm.startswith(c) and 9 <= len(norm) - len(c) <= 10), norm[:-9])
    last4 = norm[-4:]
    return f"+{cc} ••• {last4[:2]} {last4[2:]}".replace("+ ", "+")


def normalize_card(raw: str) -> str | None:
    d = digits(raw)
    return d if len(d) == 16 else None


def normalize_username(raw: str) -> str | None:
    v = re.sub(r"\s+", "", raw or "").lstrip("@").lower()
    return v if re.fullmatch(r"[a-z0-9_]{3,32}", v) else None


def normalize_url(raw: str) -> str | None:
    v = (raw or "").strip().lower()
    v = re.sub(r"^[a-z]+://", "", v)
    v = re.sub(r"^www\.", "", v)
    v = v.rstrip("/").rstrip(".,;:!?)»\"'")
    return v or None


def make_phone(raw: str) -> Identifier | None:
    norm = normalize_phone(raw)
    if not norm:
        return None
    return Identifier("phone", "+" + norm, keyed_hash("phone", norm), phone_display(norm))


def make_card(raw: str) -> Identifier | None:
    norm = normalize_card(raw)
    if not norm:
        return None
    return Identifier("card", norm, keyed_hash("card", norm), f"•••• {norm[-4:]}")


def make_username(raw: str) -> Identifier | None:
    norm = normalize_username(raw)
    if not norm:
        return None
    return Identifier("username", "@" + norm, keyed_hash("username", norm), "@" + norm)


def make_url(raw: str) -> Identifier | None:
    norm = normalize_url(raw)
    if not norm:
        return None
    m = TG_LINK_RE.match(norm)
    if m:  # t.me/channel is the same thing as @channel
        return make_username(m.group(1))
    display = norm if len(norm) <= 48 else norm[:45] + "…"
    return Identifier("url", norm, keyed_hash("url", norm), display)


def make_username_or_url(raw: str) -> Identifier | None:
    v = (raw or "").strip()
    if not v:
        return None
    if v.startswith("@") or re.fullmatch(r"[A-Za-z0-9_]{3,32}", v):
        return make_username(v)
    return make_url(v)


def classify(raw: str) -> Identifier | None:
    """Detect the kind of a single user-entered value (pre-payment check).

    card = 16 digits; phone = 9–12 digits (+ optional country prefix);
    starts with @ / http / contains a dot or letters → username or url.
    """
    v = (raw or "").strip()
    if not v:
        return None
    if v.startswith("@") or re.search(r"[A-Za-z]", v) or "/" in v:
        return make_username_or_url(v)
    d = digits(v)
    if len(d) == 16:
        return make_card(d)
    if 9 <= len(d) <= 13:
        return make_phone(v)
    return None
