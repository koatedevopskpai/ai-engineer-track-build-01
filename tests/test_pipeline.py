import os

import pytest

from rag import pipeline


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn
        self.closed = False

    def execute(self, sql, params=None):
        self.conn.executed.append((sql, params))
        if sql.strip().upper().startswith("SELECT"):
            self.conn.results = [(doc,) for doc in self.conn.docs]

    def fetchall(self):
        return self.conn.results

    def close(self):
        self.closed = True


class FakeConnection:
    def __init__(self, docs=None):
        self.docs = docs or []
        self.executed = []
        self.results = []
        self.committed = False
        self.closed = False

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.committed = True

    def close(self):
        self.closed = True


def test_retrieve_uses_injected_embedder_and_connection_and_closes_connection():
    conn = FakeConnection(docs=["alpha", "beta"])
    docs = pipeline.retrieve("a query", k=2, embed=lambda _: [0.1, 0.2], conn_factory=lambda: conn)
    assert docs == ["alpha", "beta"]
    sql, params = conn.executed[-1]
    assert "ORDER BY embedding <=> %s::vector LIMIT %s" in sql
    assert params == ([0.1, 0.2], 2)
    assert conn.closed is True


def test_retrieve_accepts_embedders_with_tolist():
    class ArrayLike:
        def tolist(self):
            return [0.5, 0.5]

    conn = FakeConnection(docs=["doc"])
    assert pipeline.retrieve("q", embed=lambda _: ArrayLike(), conn_factory=lambda: conn) == ["doc"]
    assert conn.executed[-1][1] == ([0.5, 0.5], 3)


def test_ingest_chunks_on_blank_lines_and_inserts_each_paragraph(tmp_path):
    corpus = tmp_path / "corpus.txt"
    corpus.write_text("First paragraph.\n\nSecond paragraph.\n\n\n\nThird paragraph.\n", encoding="utf-8")
    conn = FakeConnection()
    count = pipeline.ingest(corpus, embed=lambda text: [float(len(text))], conn_factory=lambda: conn)
    assert count == 3
    inserts = [(sql, params) for sql, params in conn.executed if sql.startswith("INSERT")]
    assert len(inserts) == 3
    assert inserts[0][1] == ("First paragraph.", [16.0])
    assert conn.committed is True
    assert conn.closed is True


def test_build_table_creates_extension_and_chunks_table():
    conn = FakeConnection()
    pipeline.build_table(conn.cursor())
    sqls = [sql for sql, _ in conn.executed]
    assert "CREATE EXTENSION IF NOT EXISTS vector" in sqls[0]
    assert "CREATE TABLE IF NOT EXISTS chunks" in sqls[1]


def test_get_embedder_is_cached_per_model_name():
    calls = []

    class FakeSentenceTransformer:
        def __init__(self, name):
            calls.append(name)

    fake_module = type("M", (), {"SentenceTransformer": FakeSentenceTransformer})
    import sys

    pipeline.get_embedder.cache_clear()
    sys.modules["sentence_transformers"] = fake_module
    try:
        first = pipeline.get_embedder("tiny-test-model")
        second = pipeline.get_embedder("tiny-test-model")
        assert first is second
        assert calls == ["tiny-test-model"]
    finally:
        sys.modules.pop("sentence_transformers", None)
        pipeline.get_embedder.cache_clear()


@pytest.mark.integration
def test_pgvector_cosine_query_integration():
    """Requires a reachable pgvector database (CI integration job). Skipped otherwise."""
    psycopg2 = pytest.importorskip("psycopg2")
    pytest.importorskip("pgvector")
    from pgvector.psycopg2 import register_vector

    dsn = os.getenv("PGVECTOR_DSN", "postgresql://ai:ai@localhost:5432/rag")
    try:
        conn = psycopg2.connect(dsn, connect_timeout=3)
    except Exception as exc:  # pragma: no cover - local skip path
        pytest.skip(f"pgvector database not reachable: {exc}")
    try:
        conn.autocommit = True
        cur = conn.cursor()
        cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
        register_vector(conn)
        cur.execute("DROP TABLE IF EXISTS chunks_ci_test")
        cur.execute(
            "CREATE TABLE chunks_ci_test (id SERIAL PRIMARY KEY, content TEXT, embedding vector(3))"
        )
        cur.execute(
            "INSERT INTO chunks_ci_test (content, embedding) VALUES (%s, %s), (%s, %s)",
            ("near", [1.0, 0.0, 0.0], "far", [0.0, 1.0, 0.0]),
        )
        cur.execute(
            "SELECT content FROM chunks_ci_test ORDER BY embedding <=> %s::vector LIMIT 1",
            ([0.9, 0.1, 0.0],),
        )
        assert cur.fetchone()[0] == "near"
        cur.execute("DROP TABLE chunks_ci_test")
        cur.close()
    finally:
        conn.close()
