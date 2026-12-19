"""Load the legal knowledge base into legal_chunks.

Reads data/legal/manifest.json → .docx (python-docx), text PDFs (pypdf), .txt
excerpts; splits by article ("Статья N", "Article N", "Моддаи N.", "Paragraph N");
long articles are split further; embeddings are computed if a Gemini key is set
(otherwise the server falls back to lexical search and the core articles, and
backfills embeddings at startup once a key is available).

Usage:  python scripts/load_legal.py [--no-embed]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings
from app.db import connect, vec_to_blob
from app.services.llm import LLMError, llm

LEGAL_DIR = settings.DATA_DIR / "legal"
HEADING_RE = re.compile(r"(?:(?:^|\n)[ \t]*(?:Статья|Article|Paragraph)[ \t]+(\d+)\b\.?|Моддаи[ \t]+(\d+)\.)")
MAX_CHUNK = 1800


def read_docx(path: Path) -> str:
    import docx

    d = docx.Document(str(path))
    return "\n".join(p.text for p in d.paragraphs if p.text.strip())


def read_pdf(path: Path) -> str:
    from pypdf import PdfReader

    return "\n".join((p.extract_text() or "") for p in PdfReader(str(path)).pages)


def read_any(path: Path) -> str:
    if path.suffix == ".docx":
        return read_docx(path)
    if path.suffix == ".pdf":
        return read_pdf(path)
    return path.read_text(encoding="utf-8")


def clean(text: str) -> str:
    text = text.replace("\u00a0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    # chapter headings glued to the end of the previous article
    text = re.sub(r"\n?CHAPTER \d+\.[^\n]*", "", text)
    text = re.sub(r"БОБИ \d+\.[^М]{0,200}?(?=Моддаи)", "", text)
    text = re.sub(r"ГЛАВА \d+\.[^\n]*", "", text)
    return text.strip()


def split_articles(text: str) -> list[tuple[str | None, str]]:
    """[(article_number or None for preamble, text)]. Headings must be sequential (1, 2, 3…)
    so cross-references like 'моддаи 17-и Қонуни мазкур' are not treated as headings."""
    cuts: list[tuple[int, str]] = []
    expected = 1
    for m in HEADING_RE.finditer(text):
        n = int(m.group(1) or m.group(2))
        if n == expected:
            cuts.append((m.start(), str(n)))
            expected += 1
    if not cuts:
        return [(None, text)]
    out: list[tuple[str | None, str]] = []
    if cuts[0][0] > 0:
        out.append((None, text[: cuts[0][0]]))
    for i, (pos, num) in enumerate(cuts):
        end = cuts[i + 1][0] if i + 1 < len(cuts) else len(text)
        out.append((num, text[pos:end]))
    return [(a, t.strip()) for a, t in out if t.strip()]


def subchunks(text: str, limit: int = MAX_CHUNK) -> list[str]:
    if len(text) <= limit:
        return [text]
    head = text.split("\n", 1)[0][:150] if "\n" in text[:200] else ""
    pieces = re.split(r"(?<=[.;:])\s+|\n", text)
    out, cur = [], ""
    for p in pieces:
        if len(cur) + len(p) + 1 > limit and cur:
            out.append(cur.strip())
            cur = (head + "\n") if head and not cur.startswith(head) else ""
        cur += p + " "
    if cur.strip():
        out.append(cur.strip())
    return out


def build_chunks() -> list[dict]:
    manifest = json.loads((LEGAL_DIR / "manifest.json").read_text(encoding="utf-8"))
    docs = manifest["docs"]
    chunks: list[dict] = []
    for f in manifest["files"]:
        path = LEGAL_DIR / f["file"]
        if not path.exists():
            print(f"  ! missing {path.name}, skipped")
            continue
        doc = docs[f["doc"]]
        text = clean(read_any(path))
        arts = split_articles(text)
        n_before = len(chunks)
        for article, body in arts:
            if article is None and len(body) < 200:
                continue
            for piece in subchunks(body):
                chunks.append(
                    {
                        "doc_key": f["doc"],
                        "doc_title": doc["title"].get(f["lang"]) or doc["title"]["ru"],
                        "country": doc.get("country"),
                        "article": article,
                        "lang": f["lang"],
                        "text": piece,
                    }
                )
        print(
            f"  {path.name:28s} {len(text):6d} chars → {len([a for a in arts if a[0]])} articles, "
            f"{len(chunks) - n_before} chunks"
        )
    return chunks


async def main(embed: bool) -> None:
    print("Reading legal documents…")
    chunks = build_chunks()
    vectors = [None] * len(chunks)
    if embed and llm.enabled:
        print(f"Embedding {len(chunks)} chunks with {settings.EMBED_MODEL}…")
        try:
            vectors = await llm.embed([c["text"] for c in chunks])
        except LLMError as exc:
            print(f"  ! embeddings failed ({exc}); storing without embeddings")
    elif embed:
        print("No GEMINI_API_KEY — storing without embeddings (server will backfill later).")

    db = await connect(settings.DB_PATH)
    await db.execute("DELETE FROM legal_chunks")
    await db.executemany(
        "INSERT INTO legal_chunks (doc_key, doc_title, country, article, lang, text, embedding) VALUES (?,?,?,?,?,?,?)",
        [
            (c["doc_key"], c["doc_title"], c["country"], c["article"], c["lang"], c["text"], vec_to_blob(v))
            for c, v in zip(chunks, vectors, strict=True)
        ],
    )
    await db.commit()
    await db.close()
    print(f"Done: {len(chunks)} chunks in {settings.DB_PATH}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-embed", action="store_true", help="skip embeddings")
    asyncio.run(main(embed=not ap.parse_args().no_embed))
