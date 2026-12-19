"""Card number facts that need no external service: checksum (Luhn) and payment system by the first digits.

The card number itself is never stored: callers pass the digits, get facts back, and only the HMAC is kept.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache

from app.config import settings


@dataclass(frozen=True)
class CardFacts:
    valid: bool  # Luhn checksum passes
    system: str | None  # mir / visa / … (None = unknown)
    system_name: str | None
    country: str | None  # ISO code for national systems (Мир → RU), None for international ones


def luhn_ok(number: str) -> bool:
    if not number.isdigit() or not 12 <= len(number) <= 19:
        return False
    total = 0
    for i, ch in enumerate(reversed(number)):
        d = int(ch)
        if i % 2 == 1:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


@lru_cache(maxsize=1)
def _systems() -> tuple[dict, ...]:
    data = json.loads((settings.DATA_DIR / "card_bins.json").read_text(encoding="utf-8"))
    return tuple(data["systems"])


def card_facts(number: str) -> CardFacts:
    for s in _systems():
        for lo, hi in s["ranges"]:
            prefix = number[: len(lo)]
            if len(prefix) == len(lo) and int(lo) <= int(prefix) <= int(hi):
                return CardFacts(luhn_ok(number), s["id"], s["name"], s.get("country"))
    return CardFacts(luhn_ok(number), None, None, None)
