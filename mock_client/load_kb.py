"""Ingest the mock client knowledge base into pgvector through rag.pipeline.ingest.

Requires Postgres with pgvector running and PGVECTOR_DSN configured (see README).
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rag.pipeline import ingest  # noqa: E402


def main() -> int:
    kb_path = Path(__file__).resolve().parent / "kb" / "articles.jsonl"
    articles = [json.loads(line) for line in kb_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    with tempfile.TemporaryDirectory() as tmp:
        corpus = Path(tmp) / "corpus.txt"
        corpus.write_text("\n\n".join(a["body"] for a in articles) + "\n", encoding="utf-8")
        count = ingest(corpus)
    print(f"ingested {count} knowledge-base articles from {kb_path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
