"""Offline retrieval helpers used by the deterministic CI gate and the demo.

No model download and no network: text is embedded with a deterministic
hash-based 384-dimension embedder and ranked by cosine similarity in memory.
"""
from __future__ import annotations

import hashlib
import math
import re

DIM = 384


class HashEmbedder:
    """Deterministic 384-dimensional embedder using prefix-truncated token hashing."""

    dim = DIM

    def encode(self, text: str) -> list[float]:
        vec = [0.0] * DIM
        for token in re.findall(r"[a-z0-9]+", text.lower()):
            digest = hashlib.sha256(token[:5].encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % DIM
            sign = 1.0 if digest[4] % 2 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec))
        return [v / norm for v in vec] if norm else vec


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def rank(query_vec: list[float], doc_vecs: list[list[float]]) -> list[int]:
    """Return document indices ordered by descending cosine similarity."""
    return sorted(range(len(doc_vecs)), key=lambda i: cosine(query_vec, doc_vecs[i]), reverse=True)


class InMemoryRetriever:
    """Callable retriever compatible with ``agent.graph.build_graph``."""

    def __init__(self, documents: list[str], embedder: HashEmbedder | None = None):
        self.documents = list(documents)
        self.embedder = embedder or HashEmbedder()
        self._doc_vecs = [self.embedder.encode(doc) for doc in self.documents]

    def __call__(self, query: str, k: int = 3) -> list[str]:
        order = rank(self.embedder.encode(query), self._doc_vecs)
        return [self.documents[i] for i in order[:k]]
