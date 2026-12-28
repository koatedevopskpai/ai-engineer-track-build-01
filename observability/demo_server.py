"""Offline demo API for the observability README demo.

Serves the real FastAPI app and LangGraph workflow against the mock client pack
(scripted LLM + hash-based retriever), so Prometheus and Grafana can be
demonstrated without Ollama, Postgres or network access.

Run:  uvicorn observability.demo_server:app --port 8080

This is a local demo only: the LLM is scripted and costs are simulated.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import api.app as api_module  # noqa: E402
from agent.graph import PENDING_APPROVAL, build_graph  # noqa: E402
from guardrails.security import redact_pii  # noqa: E402
from mock_client.run_demo import UNGROUNDED_DRAFT, load_pack  # noqa: E402
from rag.offline import InMemoryRetriever  # noqa: E402

app = api_module.app  # uvicorn target


class MockClientLLM:
    """Scripted LLM that answers for any mock-client ticket found in the prompt."""

    def __init__(self, lookup: dict[str, dict]):
        self.lookup = lookup  # redacted ticket body -> expected outcome (+ article bodies)

    def _match(self, prompt: str) -> dict | None:
        for body, entry in self.lookup.items():
            if body and body in prompt:
                return entry
        return None

    def invoke(self, prompt: str):
        entry = self._match(prompt)
        if "Return only one of L1/L2/L3" in prompt:
            text = entry["tier"] if entry and entry["tier"] else "L1"
        elif entry and entry["path"] == PENDING_APPROVAL:
            text = " ".join(entry["bodies"])
        else:
            text = UNGROUNDED_DRAFT
        usage = {"input_tokens": len(prompt.split()), "output_tokens": len(text.split())}
        return SimpleNamespace(content=text, usage_metadata=usage)


def _build():
    pack = load_pack()
    bodies = {a["id"]: a["body"] for a in pack["articles"]}
    lookup = {}
    for ticket in pack["tickets"]:
        expected = ticket["expected"]
        lookup[redact_pii(ticket["body"])] = {
            "tier": expected["tier"],
            "path": expected["path"],
            "bodies": [bodies[aid] for aid in expected["articles"]],
        }
    llm = MockClientLLM(lookup)
    graph = build_graph(llm, InMemoryRetriever(list(bodies.values())), model_name="mock-client-demo")
    return graph


_DEMO_GRAPH = _build()
api_module.app.dependency_overrides[api_module.get_agent_graph] = lambda: _DEMO_GRAPH
