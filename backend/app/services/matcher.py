"""Similar reports (semantic + lexical) and identifier matches against the reports DB."""

from __future__ import annotations

import logging

import numpy as np

from app.config import settings
from app.db import blob_to_vec, get_db
from app.schemas import IdentifierMatch, SimilarReport
from app.services.hashing import Identifier
from app.services.vectors import LexicalIndex, SemanticIndex

log = logging.getLogger("onesafe.matcher")


class ReportIndex:
    def __init__(self) -> None:
        self.semantic = SemanticIndex(settings.EMBED_DIM)
        self.lexical = LexicalIndex()
        self.meta: dict[int, dict] = {}

    async def load(self) -> None:
        db = get_db()
        rows = await (
            await db.execute("SELECT id, created_at, scheme_type, country, ad_text, embedding FROM reports")
        ).fetchall()
        self.semantic = SemanticIndex(settings.EMBED_DIM)
        self.lexical = LexicalIndex()
        self.meta = {}
        sem_items = []
        for r in rows:
            self._meta(r["id"], r["created_at"], r["scheme_type"], r["country"], r["ad_text"])
            self.lexical.add(r["id"], r["ad_text"])
            sem_items.append((r["id"], blob_to_vec(r["embedding"])))
        self.semantic.bulk_load(sem_items)
        log.info("Report index: %d reports, %d with embeddings", len(rows), len(self.semantic))

    def _meta(self, rid: int, created_at: str, scheme: str, country: str | None, text: str | None) -> None:
        preview = None
        if text:
            preview = text[:80] + ("…" if len(text) > 80 else "")
        self.meta[rid] = {"created_at": created_at, "scheme_type": scheme, "country": country, "preview": preview}

    def add(
        self,
        rid: int,
        created_at: str,
        scheme: str,
        country: str | None,
        text: str | None,
        embedding: np.ndarray | None,
    ) -> None:
        self._meta(rid, created_at, scheme, country, text)
        self.lexical.add(rid, text)
        self.semantic.add(rid, embedding)

    def set_embedding(self, rid: int, embedding: np.ndarray) -> None:
        if rid not in self.semantic.ids:
            self.semantic.add(rid, embedding)

    def similar(self, text: str, embedding: np.ndarray | None, k: int = 3) -> list[SimilarReport]:
        best: dict[int, float] = {}
        for rid, s in self.semantic.search(embedding, k=k, threshold=settings.SIMILARITY_THRESHOLD):
            best[rid] = max(best.get(rid, 0.0), s)
        lt, st = settings.LEXICAL_THRESHOLD, settings.SIMILARITY_THRESHOLD
        for rid, s in self.lexical.search(text, k=k, threshold=lt):
            # Map lexical [lt..1] onto [st..1]: a near-duplicate counts as a semantic match.
            mapped = st + (s - lt) / max(1e-6, 1 - lt) * (1 - st)
            best[rid] = max(best.get(rid, 0.0), mapped)
        out = []
        for rid, s in sorted(best.items(), key=lambda x: -x[1])[:k]:
            m = self.meta.get(rid)
            if not m:
                continue
            out.append(
                SimilarReport(
                    report_id=rid,
                    similarity=round(min(s, 1.0), 3),
                    scheme_type=m["scheme_type"],
                    country=m["country"],
                    ad_text_preview=m["preview"],
                    created_at=m["created_at"],
                )
            )
        return out


report_index = ReportIndex()


async def lookup_identifiers(idents: list[Identifier]) -> list[IdentifierMatch]:
    """Identifiers that already have reports, with the number of distinct reporters and last report date.

    One person reporting the same number five times counts once (reporter = device id or IP)."""
    if not idents:
        return []
    db = get_db()
    out: list[IdentifierMatch] = []
    for ident in idents:
        row = await (
            await db.execute(
                """SELECT COUNT(DISTINCT COALESCE(r.reporter_hash, 'r' || r.id)) AS n, MAX(r.created_at) AS last
               FROM identifiers i JOIN reports r ON r.id = i.report_id
               WHERE i.value_hash = ?""",
                (ident.value_hash,),
            )
        ).fetchone()
        if row and row["n"]:
            out.append(
                IdentifierMatch(
                    kind=ident.kind, display=ident.display, reports_count=row["n"], last_reported_at=row["last"]
                )
            )
    return out


async def identifier_info(ident: Identifier) -> tuple[int, str | None, list[str]]:
    db = get_db()
    row = await (
        await db.execute(
            """SELECT COUNT(DISTINCT COALESCE(r.reporter_hash, 'r' || r.id)) AS n, MAX(r.created_at) AS last
           FROM identifiers i JOIN reports r ON r.id = i.report_id WHERE i.value_hash = ?""",
            (ident.value_hash,),
        )
    ).fetchone()
    schemes = await (
        await db.execute(
            """SELECT r.scheme_type, COUNT(*) AS c FROM identifiers i JOIN reports r ON r.id = i.report_id
           WHERE i.value_hash = ? GROUP BY r.scheme_type ORDER BY c DESC""",
            (ident.value_hash,),
        )
    ).fetchall()
    return (row["n"] or 0), row["last"], [s["scheme_type"] for s in schemes]
