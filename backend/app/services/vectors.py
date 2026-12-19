"""In-memory search indexes.

SemanticIndex: Gemini embeddings in a numpy matrix (cosine = dot of unit vectors).
LexicalIndex:  word uni+bigram shingles, works with no network at all. Scam ads are
               copy-pasted templates, so near-duplicate detection is valuable even
               when the embedding API is unreachable.
"""

from __future__ import annotations

import math
import re
import zlib
from collections import Counter

import numpy as np

WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)


class SemanticIndex:
    def __init__(self, dim: int) -> None:
        self.dim = dim
        self.ids: list[int] = []
        self.matrix = np.zeros((0, dim), dtype=np.float32)

    def __len__(self) -> int:
        return len(self.ids)

    def add(self, item_id: int, vec: np.ndarray | None) -> None:
        if vec is None or vec.shape[0] != self.dim:
            return
        n = float(np.linalg.norm(vec))
        if not n:
            return
        self.ids.append(item_id)
        self.matrix = np.vstack([self.matrix, (vec / n).astype(np.float32)[None, :]])

    def bulk_load(self, items: list[tuple[int, np.ndarray]]) -> None:
        rows = [(i, v) for i, v in items if v is not None and v.shape[0] == self.dim]
        self.ids = [i for i, _ in rows]
        if rows:
            m = np.vstack([v for _, v in rows]).astype(np.float32)
            norms = np.linalg.norm(m, axis=1, keepdims=True)
            norms[norms == 0] = 1
            self.matrix = m / norms
        else:
            self.matrix = np.zeros((0, self.dim), dtype=np.float32)

    def search(self, vec: np.ndarray | None, k: int = 3, threshold: float = -1.0) -> list[tuple[int, float]]:
        if vec is None or not self.ids or vec.shape[0] != self.dim:
            return []
        q = vec / (float(np.linalg.norm(vec)) or 1.0)
        sims = self.matrix @ q.astype(np.float32)
        order = np.argsort(-sims)[:k]
        return [(self.ids[i], float(sims[i])) for i in order if sims[i] >= threshold]


def shingles(text: str) -> dict[int, float]:
    words = [re.sub(r"\d", "0", w) for w in WORD_RE.findall((text or "").lower())]
    words = [w for w in words if len(w) > 1]
    feats = Counter(words)
    feats.update(f"{a} {b}" for a, b in zip(words, words[1:], strict=False))
    vec = {zlib.crc32(f.encode()): 1.0 + math.log(c) for f, c in feats.items()}
    norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
    return {k: v / norm for k, v in vec.items()}


class LexicalIndex:
    def __init__(self) -> None:
        self.docs: dict[int, dict[int, float]] = {}

    def __len__(self) -> int:
        return len(self.docs)

    def add(self, item_id: int, text: str | None) -> None:
        if text and text.strip():
            self.docs[item_id] = shingles(text)

    def search(self, text: str, k: int = 3, threshold: float = 0.0) -> list[tuple[int, float]]:
        if not text or not self.docs:
            return []
        q = shingles(text)
        scored = []
        for item_id, d in self.docs.items():
            small, big = (q, d) if len(q) < len(d) else (d, q)
            s = sum(v * big.get(t, 0.0) for t, v in small.items())
            if s >= threshold:
                scored.append((item_id, s))
        scored.sort(key=lambda x: -x[1])
        return scored[:k]
