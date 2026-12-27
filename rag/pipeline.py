"""pgvector-backed RAG pipeline with lazy, injectable dependencies.

Importing this module performs no I/O: psycopg2, pgvector and the embedding
model are loaded on first use. Tests inject ``embed`` and ``conn_factory``.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Callable

from config import get_settings

DEFAULT_EMBEDDING_MODEL = "all-MiniLM-L6-v2"


@lru_cache(maxsize=2)
def get_embedder(model_name: str = DEFAULT_EMBEDDING_MODEL):
    """Return a cached SentenceTransformer embedder (downloads/loads on first call)."""
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(model_name)


def _embed(text: str, embed: Callable[[str], object] | None = None) -> list[float]:
    vector = embed(text) if embed is not None else get_embedder().encode(text)
    if hasattr(vector, "tolist"):
        vector = vector.tolist()
    return vector  # type: ignore[return-value]


def _connect():
    import psycopg2
    from pgvector.psycopg2 import register_vector

    conn = psycopg2.connect(get_settings().pgvector_dsn)
    register_vector(conn)
    return conn


def build_table(cur) -> None:
    cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
    cur.execute(
        """CREATE TABLE IF NOT EXISTS chunks (
        id SERIAL PRIMARY KEY, content TEXT, embedding vector(384))"""
    )


def ingest(text_path, embed: Callable[[str], object] | None = None, conn_factory=None) -> int:
    """Chunk a text file on blank lines, embed each paragraph and store it in pgvector."""
    conn = (conn_factory or _connect)()
    try:
        cur = conn.cursor()
        cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
        build_table(cur)
        with open(text_path, encoding="utf-8") as f:
            paragraphs = [p for p in f.read().split("\n\n") if p.strip()]
        for para in paragraphs:
            cur.execute(
                "INSERT INTO chunks (content, embedding) VALUES (%s,%s)",
                (para, _embed(para, embed)),
            )
        conn.commit()
        cur.close()
    finally:
        conn.close()
    return len(paragraphs)


def retrieve(
    query: str,
    k: int = 3,
    embed: Callable[[str], object] | None = None,
    conn_factory=None,
) -> list[str]:
    """Return the k most similar chunks (pgvector cosine distance) for a query."""
    emb = _embed(query, embed)
    conn = (conn_factory or _connect)()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT content FROM chunks ORDER BY embedding <=> %s::vector LIMIT %s",
            (emb, k),
        )
        docs = [row[0] for row in cur.fetchall()]
        cur.close()
    finally:
        conn.close()
    return docs
