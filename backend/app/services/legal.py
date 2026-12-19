"""Legal RAG: search law/agreement fragments and keep the model from inventing articles.

Chunks come from scripts/load_legal.py. At startup all chunks (with embeddings)
are loaded into memory. Retrieval = semantic top-k (if an embedding is available)
+ the core articles every analysis may cite (Art. 1 agency definition, Art. 17, 18)
+ the destination country's agreement when the country is known.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass

import numpy as np

from app.config import settings
from app.db import blob_to_vec, get_db
from app.schemas import LegalSource
from app.services.vectors import LexicalIndex, SemanticIndex

log = logging.getLogger("onesafe.legal")

ARTICLE_WORD = {
    "article": {"ru": "ст.", "tg": "моддаи", "en": "Art."},
    "paragraph": {"ru": "п.", "tg": "банди", "en": "para."},
}
CORE_LAW_ARTICLES = ("1", "17", "18")
AGENCY_HINTS = ("employment agencies –", "агентиҳои бокортаъминкунӣ -", "employment agenc", "бокортаъминкунӣ")


@dataclass
class Chunk:
    id: int
    doc_key: str
    doc_title: str
    country: str | None
    article: str | None
    lang: str
    text: str


class LegalIndex:
    def __init__(self) -> None:
        self.docs: dict[str, dict] = {}
        self.chunks: dict[int, Chunk] = {}
        self.semantic = SemanticIndex(settings.EMBED_DIM)
        self.lexical = LexicalIndex()

    def load_manifest(self) -> None:
        path = settings.DATA_DIR / "legal" / "manifest.json"
        try:
            self.docs = json.loads(path.read_text(encoding="utf-8"))["docs"]
        except (OSError, ValueError, KeyError):
            log.warning("Legal manifest missing: %s", path)
            self.docs = {}

    async def load(self) -> None:
        self.load_manifest()
        rows = await (
            await get_db().execute(
                "SELECT id, doc_key, doc_title, country, article, lang, text, embedding FROM legal_chunks"
            )
        ).fetchall()
        self.chunks = {}
        self.lexical = LexicalIndex()
        sem = []
        for r in rows:
            c = Chunk(r["id"], r["doc_key"], r["doc_title"], r["country"], r["article"], r["lang"], r["text"])
            self.chunks[c.id] = c
            self.lexical.add(c.id, c.text)
            sem.append((c.id, blob_to_vec(r["embedding"])))
        self.semantic = SemanticIndex(settings.EMBED_DIM)
        self.semantic.bulk_load(sem)
        log.info("Legal index: %d chunks, %d with embeddings", len(self.chunks), len(self.semantic))
        if not self.chunks:
            log.warning("No legal chunks loaded — run scripts/load_legal.py")

    # ------------------------------------------------------------ labels
    def label(self, chunk: Chunk, lang: str) -> str:
        doc = self.docs.get(chunk.doc_key, {})
        short = (doc.get("short") or {}).get(lang) or chunk.doc_title
        if not chunk.article:
            return short
        unit = ARTICLE_WORD.get(doc.get("unit", "article"), ARTICLE_WORD["article"])[lang]
        return f"{short}, {unit} {chunk.article}"

    def law_label(self, article: str, lang: str) -> str:
        doc = self.docs.get("law", {})
        short = (doc.get("short") or {}).get(lang) or "Закон РТ «О миграции»"
        return f"{short}, {ARTICLE_WORD['article'][lang]} {article}"

    def doc_title(self, chunk: Chunk, lang: str) -> str:
        return ((self.docs.get(chunk.doc_key) or {}).get("title") or {}).get(lang) or chunk.doc_title

    def to_source(self, chunk: Chunk, lang: str) -> LegalSource:
        snippet = re.sub(r"\s+", " ", chunk.text).strip()
        return LegalSource(
            ref=self.label(chunk, lang),
            doc_title=self.doc_title(chunk, lang),
            article=chunk.article,
            country=chunk.country,
            snippet=snippet[:300] + ("…" if len(snippet) > 300 else ""),
        )

    # ------------------------------------------------------------ retrieval
    def _law_lang(self, lang: str) -> str:
        return "tg" if lang == "tg" else "en"  # the law exists in Tajik (original) and English

    def core_chunks(self, lang: str) -> list[Chunk]:
        law_lang = self._law_lang(lang)
        out: list[Chunk] = []
        for art in CORE_LAW_ARTICLES:
            cands = [c for c in self.chunks.values() if c.doc_key == "law" and c.article == art and c.lang == law_lang]
            if art == "1":
                cands = [c for c in cands if any(h in c.text.lower() for h in AGENCY_HINTS)] or cands[:1]
            out.extend(cands[:1])
        return out

    def country_chunks(self, country: str | None, limit: int = 1, embedding: np.ndarray | None = None) -> list[Chunk]:
        if not country:
            return []
        cands = [c for c in self.chunks.values() if c.country == country.upper()]
        if not cands:
            return []
        if embedding is not None:
            ids = {c.id for c in cands}
            ranked = [cid for cid, _ in self.semantic.search(embedding, k=len(self.semantic)) if cid in ids]
            if ranked:
                return [self.chunks[i] for i in ranked[:limit]]
        return cands[:limit]

    def search(
        self, text: str, embedding: np.ndarray | None, lang: str, *, country: str | None = None, k: int = 3
    ) -> list[Chunk]:
        """Top-k semantic (or lexical) hits + core law articles + country agreement. Deduplicated, max 6."""
        picked: list[Chunk] = []
        seen: set[int] = set()

        def add(chs: list[Chunk]) -> None:
            for c in chs:
                if c.id not in seen and len(picked) < 6:
                    seen.add(c.id)
                    picked.append(c)

        hits = self.semantic.search(embedding, k=k) if embedding is not None else self.lexical.search(text, k=k)
        add([self.chunks[i] for i, _ in hits if i in self.chunks])
        add(self.core_chunks(lang))
        add(self.country_chunks(country, embedding=embedding))
        return picked

    def format_for_prompt(self, chunks: list[Chunk], lang: str, max_chars: int = 1200) -> str:
        if not chunks:
            return "(нет фрагментов)"
        parts = []
        for c in chunks:
            body = re.sub(r"\s+", " ", c.text).strip()
            parts.append(f"[{self.label(c, lang)}]\n{body[:max_chars]}")
        return "\n\n".join(parts)

    # ------------------------------------------------------------ anti-hallucination
    def validate_ref(self, ref: str | None, allowed: list[Chunk], lang: str) -> str | None:
        """Return a canonical citation if `ref` points to one of the passed chunks, else None."""
        if not ref or not allowed:
            return None
        norm = _norm(ref)
        for c in allowed:
            if _norm(self.label(c, lang)) == norm or any(_norm(self.label(c, lg)) == norm for lg in ("ru", "tg", "en")):
                return self.label(c, lang)
        nums = re.findall(r"\d+", ref)
        if not nums:
            return None
        is_agreement = bool(re.search(r"соглаш|меморанд|agreement|memorand|mou|созишнома|ёддошт|eps", ref, re.I))
        for c in allowed:
            if c.article and c.article in nums and (c.doc_key != "law") == is_agreement:
                return self.label(c, lang)
        return None


def _norm(s: str) -> str:
    return re.sub(r"[\s«»“”\"'.,]+", "", s.lower())


legal_index = LegalIndex()
