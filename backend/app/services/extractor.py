"""Regex extraction of phones, card numbers, @usernames and links from free text."""

from __future__ import annotations

import re

from app.services.hashing import Identifier, make_card, make_phone, make_url, make_username

CARD_RE = re.compile(r"(?<![\d+])(?:\d[ \-]?){15}\d(?!\d)")
PHONE_RE = re.compile(r"(?<![\w+])(\+?\(?\d[\d \-()]{7,17}\d)(?!\d)")
USERNAME_RE = re.compile(r"(?<![\w@.])@([A-Za-z][A-Za-z0-9_]{3,31})\b")
EMAIL_RE = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")
URL_RE = re.compile(
    r"(?:https?://|www\.)[^\s<>\"']+"
    r"|\b(?:t\.me|telegram\.me|wa\.me|instagram\.com|vk\.com)/[^\s<>\"']+"
    r"|\b[a-z0-9][a-z0-9\-]{1,62}\.(?:com|ru|tj|org|net|info|kr|ae|me|site|online|xyz|top|pro|biz|work|jobs)\b(?:/[^\s<>\"']*)?",
    re.I,
)


def extract(text: str) -> list[Identifier]:
    """Return unique identifiers in order of appearance: cards, phones, usernames, links."""
    if not text:
        return []
    found: list[Identifier] = []
    seen: set[str] = set()

    def add(ident: Identifier | None) -> None:
        if ident and ident.value_hash not in seen:
            seen.add(ident.value_hash)
            found.append(ident)

    rest = EMAIL_RE.sub(" ", text)
    for m in CARD_RE.finditer(rest):
        add(make_card(m.group(0)))
    rest = CARD_RE.sub(" ", rest)

    for m in URL_RE.finditer(rest):
        add(make_url(m.group(0)))
    rest_no_urls = URL_RE.sub(" ", rest)

    for m in PHONE_RE.finditer(rest_no_urls):
        add(make_phone(m.group(1)))

    for m in USERNAME_RE.finditer(rest_no_urls):
        add(make_username(m.group(1)))

    return found


def mask_cards(text: str | None) -> str | None:
    """Replace card numbers with •••• 1234 so they are never stored in plain text."""
    if not text:
        return text
    return CARD_RE.sub(lambda m: f"•••• {re.sub(r'\D', '', m.group(0))[-4:]}", text)
