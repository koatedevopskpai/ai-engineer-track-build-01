"""Deterministic, offline quality gate for retrieval and grounding.

No Ollama, no Postgres, no model download: the golden set is generated locally,
embedded with a hash-based 384-dim embedder and checked for rank-1 retrieval
hit-rate and grounding. This is the gate that runs on every CI push.
"""
from __future__ import annotations

import generator
from agent.graph import ROUTE_THRESHOLD, score_groundedness
from rag.offline import DIM, HashEmbedder, InMemoryRetriever, rank

RANK1_THRESHOLD = 0.90
GROUNDING_THRESHOLD = 0.80


def _golden_data():
    cases = generator.build_cases()
    entries = [p.strip() for p in generator.build_corpus().split("\n\n") if p.strip()]
    return cases, entries


def test_hash_embedder_is_deterministic_and_384_dimensional():
    embedder = HashEmbedder()
    first = embedder.encode("reset password")
    assert len(first) == DIM
    assert first == embedder.encode("reset password")
    assert embedder.encode("completely different text") != first
    assert embedder.encode("!!!") == [0.0] * DIM


def test_rank1_retrieval_hit_rate_gate():
    cases, entries = _golden_data()
    embedder = HashEmbedder()
    doc_vecs = [embedder.encode(entry) for entry in entries]
    hits = 0
    for case in cases:
        top_index = rank(embedder.encode(case["ticket"]), doc_vecs)[0]
        if entries[top_index] == case["answer"]:
            hits += 1
    hit_rate = hits / len(cases)
    print(f"\noffline gate | rank-1 retrieval hit rate: {hit_rate:.3f} ({hits}/{len(cases)})")
    assert hit_rate >= RANK1_THRESHOLD


def test_grounding_gate_accepts_supported_answers_and_rejects_ungrounded_ones():
    cases, entries = _golden_data()
    embedder = HashEmbedder()
    doc_vecs = [embedder.encode(entry) for entry in entries]
    grounded = 0
    for case in cases:
        top = entries[rank(embedder.encode(case["ticket"]), doc_vecs)[0]]
        confidence = score_groundedness({"context": [top], "draft": case["answer"]})["confidence"]
        if confidence >= ROUTE_THRESHOLD:
            grounded += 1
    grounded_rate = grounded / len(cases)

    ungrounded = score_groundedness(
        {"context": [entries[0]], "draft": "This answer is not supported by any retrieved context."}
    )["confidence"]
    print(f"offline gate | grounded answer rate: {grounded_rate:.3f} ({grounded}/{len(cases)})")
    assert grounded_rate >= GROUNDING_THRESHOLD
    assert ungrounded < ROUTE_THRESHOLD


def test_in_memory_retriever_returns_top_k_documents():
    retriever = InMemoryRetriever(["reset password portal", "invoice payment terms", "api key rotation"])
    assert retriever("I forgot my password", k=1) == ["reset password portal"]
    assert len(retriever("invoice", k=2)) == 2
