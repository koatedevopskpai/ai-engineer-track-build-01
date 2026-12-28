"""Offline demonstration of the full support-agent workflow on the mock client.

For every ticket in ``tickets/tickets.jsonl`` this script runs the real graph
(screen_input -> classify_ticket -> retrieve_and_draft -> score_groundedness -> route_after_groundedness) and the real HITL functions
using a scripted LLM and the hash-based in-memory retriever, then records a human
decision for pending cases. No network, Ollama or Postgres is needed.

Run:  python mock_client/run_demo.py
Exit code 0 when every ticket reaches its expected outcome.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent.graph import (  # noqa: E402
    BLOCKED,
    BLOCKED_INJECTION,
    ESCALATE,
    PENDING_APPROVAL,
    SENT,
    build_graph,
)
from agent.hitl import record_decision, run_with_approval  # noqa: E402
from rag.offline import InMemoryRetriever  # noqa: E402

PACK_DIR = Path(__file__).resolve().parent
UNGROUNDED_DRAFT = "Escalate: this needs human expert judgement beyond the available documentation."


class ScriptedLLM:
    """Deterministic stand-in for the chat model: returns the scripted tier and draft."""

    def __init__(self, tier: str, draft: str):
        self.tier = tier
        self.draft = draft
        self.calls = 0

    def invoke(self, prompt: str):
        self.calls += 1
        text = self.tier if "Return only one of L1/L2/L3" in prompt else self.draft
        usage = {"input_tokens": len(prompt.split()), "output_tokens": len(text.split())}
        return SimpleNamespace(content=text, usage_metadata=usage)


def _load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def load_pack(base_dir: Path | None = None) -> dict:
    base = Path(base_dir) if base_dir else PACK_DIR
    profile = json.loads((base / "client_profile.json").read_text(encoding="utf-8"))
    articles = _load_jsonl(base / "kb" / "articles.jsonl")
    tickets = _load_jsonl(base / "tickets" / "tickets.jsonl")
    return {"profile": profile, "articles": articles, "tickets": tickets}


def expected_final_status(ticket: dict) -> str:
    expected = ticket["expected"]
    if expected["path"] == PENDING_APPROVAL:
        return SENT if expected["decision"] == "approve" else BLOCKED
    return expected["path"]


def run(verbose: bool = True) -> dict:
    pack = load_pack()
    articles = pack["articles"]
    body_by_id = {a["id"]: a["body"] for a in articles}
    id_by_body = {a["body"]: a["id"] for a in articles}
    retriever = InMemoryRetriever([a["body"] for a in articles])

    rows = []
    for ticket in pack["tickets"]:
        expected = ticket["expected"]
        draft = (
            " ".join(body_by_id[aid] for aid in expected["articles"])
            if expected["path"] == PENDING_APPROVAL
            else UNGROUNDED_DRAFT
        )
        llm = ScriptedLLM(expected["tier"] or "L1", draft)
        graph = build_graph(llm, retriever, model_name="scripted-demo-llm")

        result = run_with_approval(graph, ticket["body"])
        first_status = result["status"]
        status = first_status
        if first_status == PENDING_APPROVAL:
            status = record_decision(graph, result["case_id"], expected["decision"] == "approve")["status"]

        retrieved_ids = [id_by_body.get(doc, "?") for doc in result["context"]]
        row = {
            "ticket_id": ticket["ticket_id"],
            "channel": ticket["channel"],
            "expected_tier": expected["tier"],
            "tier": result["tier"],
            "gate_status": first_status,
            "final_status": status,
            "expected_final_status": expected_final_status(ticket),
            "confidence": None if result["confidence"] is None else round(result["confidence"], 3),
            "retrieved": retrieved_ids,
            "articles_ok": set(expected["articles"]).issubset(set(retrieved_ids)),
            "llm_calls": llm.calls,
            "cost_usd": result["cost_usd"],
        }
        row["ok"] = (
            row["gate_status"] == expected["path"]
            and row["final_status"] == row["expected_final_status"]
            and row["tier"] == expected["tier"]
            and row["articles_ok"]
        )
        rows.append(row)

    summary = {
        "tickets": len(rows),
        "sent": sum(r["final_status"] == SENT for r in rows),
        "blocked_by_reviewer": sum(r["final_status"] == BLOCKED for r in rows),
        "escalated": sum(r["final_status"] == ESCALATE for r in rows),
        "blocked_injection": sum(r["final_status"] == BLOCKED_INJECTION for r in rows),
        "total_cost_usd": round(sum(r["cost_usd"] for r in rows), 6),
        "all_expected_outcomes_met": all(r["ok"] for r in rows),
    }

    if verbose:
        print(f"Client: {pack['profile']['client']} (synthetic demo environment)")
        print(f"{'Ticket':<10} {'Tier':<5} {'Gate':<18} {'Final':<18} {'Conf':<6} {'Cost($)':<9} Retrieved")
        print("-" * 100)
        for r in rows:
            conf = "" if r["confidence"] is None else f"{r['confidence']:.2f}"
            print(
                f"{r['ticket_id']:<10} {str(r['tier'] or '-'):<5} {r['gate_status']:<18} {r['final_status']:<18} "
                f"{conf:<6} {r['cost_usd']:<9.4f} {','.join(r['retrieved']) or '-'}"
            )
        print("-" * 100)
        print(
            f"{summary['tickets']} tickets | SENT {summary['sent']} | BLOCKED {summary['blocked_by_reviewer']} | "
            f"ESCALATE {summary['escalated']} | BLOCKED_INJECTION {summary['blocked_injection']} | "
            f"cost ${summary['total_cost_usd']:.4f}"
        )
        failed = [r["ticket_id"] for r in rows if not r["ok"]]
        print("All expected outcomes met." if not failed else f"Unexpected outcomes: {', '.join(failed)}")

    return {"rows": rows, "summary": summary, "ok": summary["all_expected_outcomes_met"]}


if __name__ == "__main__":
    raise SystemExit(0 if run()["ok"] else 1)
