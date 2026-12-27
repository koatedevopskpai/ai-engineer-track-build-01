"""Deterministic synthetic data generator for the support-agent golden set.

Writes ``golden_set.json`` (30 cases) and ``corpus.txt`` (5 knowledge-base
entries) to the current working directory when run as a script, or to
``out_dir`` when ``generate(out_dir)`` is called. Output is byte-for-byte
reproducible: IDs are derived with uuid5 and no runtime randomness is used.
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

N_CASES = 30
SEED = 42  # retained for provenance; generation is purely deterministic

KB = [
    (
        "password reset",
        "Users reset a forgotten password via the self-service portal at /account/reset.",
    ),
    (
        "billing cycle",
        "Invoices are generated on the 1st of each month and due within 30 days.",
    ),
    (
        "refund policy",
        "Refunds are available within 14 days of purchase if the service is unused.",
    ),
    (
        "cancel plan",
        "Subscriptions can be cancelled anytime from Settings > Plan; access ends at the cycle end.",
    ),
    (
        "api key",
        "Generate an API key under Settings > Developer; keys rotate every 90 days.",
    ),
]

TICKETS = {
    "password reset": "I forgot my password and cannot log in.",
    "billing cycle": "When is my next invoice due?",
    "refund policy": "Can I get a refund for last month?",
    "cancel plan": "How do I cancel my plan?",
    "api key": "My API key stopped working, how do I rotate it?",
}


def gen_case(i: int) -> dict:
    """Build case i, pairing each ticket with its matching knowledge-base answer."""
    topic, answer = KB[i % len(KB)]
    return {
        "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"ai-engineer-track-build-01/case/{i}")),
        "topic": topic,
        "ticket": TICKETS[topic],
        "answer": answer,
    }


def build_cases(n: int = N_CASES) -> list[dict]:
    return [gen_case(i) for i in range(n)]


def build_corpus() -> str:
    return "\n\n".join(text for _, text in KB) + "\n"


def generate(out_dir: str | Path = ".") -> tuple[list[dict], str]:
    """Write golden_set.json and corpus.txt into out_dir; return (cases, corpus)."""
    out = Path(out_dir)
    cases = build_cases()
    corpus = build_corpus()
    (out / "golden_set.json").write_text(json.dumps(cases, indent=2), encoding="utf-8")
    (out / "corpus.txt").write_text(corpus, encoding="utf-8")
    return cases, corpus


if __name__ == "__main__":
    cases, corpus = generate()
    entries = [p for p in corpus.split("\n\n") if p.strip()]
    print(f"generated {len(cases)}-case golden set + corpus ({len(entries)} KB entries)")
