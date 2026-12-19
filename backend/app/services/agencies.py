"""Registry of licensed recruitment agencies: is the agency the recruiter names on the official list?

Loaded from AGENCIES_PATH (official list, see scripts/load_agencies.py). An empty registry is reported as
"registry_unavailable" — we never call an agency unlicensed without the official list.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from app.config import settings

log = logging.getLogger("onesafe.agencies")

# Legal forms and filler words that do not identify an agency (ru / tg / en).
STOP_WORDS = {
    "ооо", "оао", "зао", "ип", "чдмм", "ҷдмм", "ҷсп", "llc", "ltd", "inc", "co", "company", "компания",
    "ширкат", "ширкати", "агентство", "агентии", "agency", "частное", "хусусӣ", "private", "по", "the", "и",
}  # fmt: skip


def normalize(text: str) -> list[str]:
    t = (text or "").lower().replace("ё", "е")
    t = re.sub(r"[«»\"'“”„`.,;:()\[\]/\\|!?+&-]", " ", t)
    return [w for w in t.split() if w and w not in STOP_WORDS]


def license_digits(text: str) -> str:
    return re.sub(r"\D", "", text or "")


@dataclass
class Agency:
    name: str
    license_no: str | None = None
    valid_until: str | None = None  # YYYY-MM-DD
    phone: str | None = None
    address: str | None = None
    aliases: list[str] = field(default_factory=list)

    def expired(self, today: date) -> bool:
        try:
            return bool(self.valid_until) and date.fromisoformat(self.valid_until) < today
        except ValueError:
            return False


@dataclass
class Registry:
    agencies: list[Agency] = field(default_factory=list)
    source: str | None = None
    updated: str | None = None

    @property
    def loaded(self) -> bool:
        return bool(self.agencies)

    def find(self, query: str) -> list[Agency]:
        """Exact licence number, or every word of the query is a word of the name / an alias."""
        q_digits = license_digits(query)
        q_words = normalize(query)
        out = []
        for a in self.agencies:
            if q_digits and len(q_digits) >= 3 and a.license_no and license_digits(a.license_no) == q_digits:
                out.append(a)
                continue
            if not q_words or not any(len(w) >= 3 for w in q_words):
                continue
            for name in (a.name, *a.aliases):
                words = normalize(name)
                if words and all(w in words for w in q_words):
                    out.append(a)
                    break
        return out[:5]


def load(path: Path | None = None) -> Registry:
    path = path or settings.AGENCIES_PATH
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Registry()
    except (OSError, ValueError) as exc:
        log.warning("Agency registry %s unreadable: %s", path, exc)
        return Registry()
    agencies = [
        Agency(
            name=str(a["name"]).strip(),
            license_no=(str(a["license_no"]).strip() or None) if a.get("license_no") else None,
            valid_until=a.get("valid_until") or None,
            phone=a.get("phone") or None,
            address=a.get("address") or None,
            aliases=[str(x) for x in a.get("aliases") or []],
        )
        for a in data.get("agencies") or []
        if str(a.get("name") or "").strip()
    ]
    return Registry(agencies, data.get("source"), data.get("updated"))


registry = Registry()


def reload() -> Registry:
    global registry
    registry = load()
    log.info("Agency registry: %d agencies%s", len(registry.agencies), "" if registry.loaded else " (not connected)")
    return registry
