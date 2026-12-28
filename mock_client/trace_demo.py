"""Print a LangGraph topology and node-by-node trace for representative mock-client tickets.

Run:
    python mock_client/trace_demo.py                       # four traces: one per path
    python mock_client/trace_demo.py --ticket TKT-1001     # one or more specific tickets
    python mock_client/trace_demo.py --decision reject     # override the human decision
    python mock_client/trace_demo.py --write-doc docs/LANGGRAPH_TRACE.md   # regenerate the sample

Uses the scripted LLM and hash-based retriever from the offline demo, so it runs
without Ollama, Postgres or network access. Cost figures are simulated at the
example rate in guardrails/security.py ($0.17/1k tokens); the trace validates
control flow (input screening, classification, retrieval, groundedness scoring, routing, approval, cost recording), not model behaviour.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent.graph import PENDING_APPROVAL, build_graph  # noqa: E402
from agent.hitl import CaseNotPending, record_decision  # noqa: E402
from mock_client.run_demo import UNGROUNDED_DRAFT, ScriptedLLM, load_pack  # noqa: E402
from rag.offline import InMemoryRetriever  # noqa: E402

DEFAULT_TICKETS = ("TKT-1001", "TKT-2006", "TKT-3002", "TKT-4001")
MODEL_NAME = "scripted-demo-llm"


def _short(value: Any, limit: int = 120) -> Any:
    if isinstance(value, str) and len(value) > limit:
        return value[:limit] + f"... ({len(value)} chars)"
    if isinstance(value, list):
        return [_short(v, limit) for v in value]
    return value


def _clean(update: dict) -> dict:
    """Make a node's state update readable (truncate long strings, summarise context)."""
    out: dict[str, Any] = {}
    for key, value in update.items():
        if key == "context":
            out[key] = [f"{len(d)} chars: {_short(d, 70)}" for d in value]
        else:
            out[key] = _short(value)
    return out


def _retriever(articles: list[dict]) -> InMemoryRetriever:
    return InMemoryRetriever([a["body"] for a in articles])


def mermaid_topology(articles: list[dict]) -> str:
    """Return the compiled graph as a Mermaid flowchart."""
    graph = build_graph(ScriptedLLM("L1", UNGROUNDED_DRAFT), _retriever(articles), model_name=MODEL_NAME)
    return graph.get_graph().draw_mermaid().strip()


def trace_ticket(ticket: dict, articles: list[dict], decision: str | None = None) -> dict:
    """Run one ticket through the graph and return a structured trace (no printing)."""
    expected = ticket["expected"]
    body_by_id = {a["id"]: a["body"] for a in articles}
    draft = (
        " ".join(body_by_id[aid] for aid in expected["articles"])
        if expected["path"] == PENDING_APPROVAL
        else UNGROUNDED_DRAFT
    )
    llm = ScriptedLLM(expected["tier"] or "L1", draft)
    graph = build_graph(llm, _retriever(articles), model_name=MODEL_NAME)
    thread_id = f"trace-{ticket['ticket_id']}"
    config = {"configurable": {"thread_id": thread_id}}

    steps = []
    for update in graph.stream({"ticket": ticket["body"]}, config=config, stream_mode="updates"):
        for node, delta in update.items():
            steps.append({"node": node, "update": delta})

    snapshot = graph.get_state(config)
    values = snapshot.values
    result: dict[str, Any] = {
        "ticket_id": ticket["ticket_id"],
        "channel": ticket["channel"],
        "body": ticket["body"],
        "expected_tier": expected["tier"],
        "steps": steps,
        "next": list(getattr(snapshot, "next", ()) or ()),
        "status": values["status"],
        "tier": values.get("tier"),
        "confidence": values.get("confidence"),
        "cost_usd": values.get("cost_usd"),
        "llm_calls": llm.calls,
        "thread_id": thread_id,
        "decision": None,
        "decision_response": None,
        "final_status": values["status"],
        "second_decision_error": None,
    }

    if values["status"] == PENDING_APPROVAL:
        chosen = decision or expected["decision"]
        approved = chosen == "approve"
        result["decision"] = "approve" if approved else "reject"
        result["decision_response"] = record_decision(graph, thread_id, approved)
        result["final_status"] = graph.get_state(config).values["status"]
        try:
            record_decision(graph, thread_id, True)
        except CaseNotPending as exc:
            result["second_decision_error"] = f"{type(exc).__name__}: {exc}"
    return result


def render_text(topology: str, traces: list[dict]) -> str:
    lines = ["=" * 108]
    if topology:
        lines += ["GRAPH TOPOLOGY (Mermaid from compiled LangGraph StateGraph)", "=" * 108, topology, ""]
    for t in traces:
        lines += [
            "=" * 108,
            f"TICKET {t['ticket_id']}  channel={t['channel']}  expected tier={t['expected_tier']}",
            f"input ticket: {t['body']!r}",
            "-" * 108,
        ]
        for i, step in enumerate(t["steps"], 1):
            payload = json.dumps(_clean(step["update"]), ensure_ascii=False)
            lines.append(f"  step {i}  node={step['node']:<15} -> {payload}")
        lines.append(f"  [checkpoint saved] thread_id={t['thread_id']}  next nodes: {tuple(t['next'])}")
        lines.append(
            f"  state.status = {t['status']}  tier={t['tier']}  confidence={t['confidence']}  "
            f"cost_usd={t['cost_usd']}  llm_calls={t['llm_calls']}"
        )
        if t["decision"]:
            approved = t["decision"] == "approve"
            lines.append(f"  HUMAN GATE: POST /approve {{case_id: '{t['thread_id']}', approve: {approved}}}")
            lines.append(f"  record_decision -> {json.dumps(t['decision_response'])}")
            lines.append(
                f"  state after decision: status={t['final_status']}  (checkpoint updated for thread_id={t['thread_id']})"
            )
            if t["second_decision_error"]:
                lines.append(f"  second decision -> {t['second_decision_error']}  (API maps this to HTTP 409)")
        lines.append("")
    return "\n".join(lines)


def render_markdown(topology: str, traces: list[dict]) -> str:
    lines = [
        "# LangGraph trace — mock client (offline)",
        "",
        "Generated by `python mock_client/trace_demo.py --write-doc docs/LANGGRAPH_TRACE.md`.",
        "",
        "> **Caveat:** this trace uses the scripted LLM and hash-based retriever from the offline demo. "
        "It validates control flow (input screening, classification, retrieval, groundedness scoring, routing, approval, cost recording), not model behaviour. "
        "`cost_usd` is a simulated cost at an example rate of $0.17/1k tokens.",
        "",
        "## Graph topology",
        "",
        "```mermaid",
        topology,
        "```",
        "",
    ]
    for t in traces:
        lines += [
            f"## {t['ticket_id']} — {t['final_status']}",
            "",
            f"- Channel: `{t['channel']}` · expected tier: `{t['expected_tier']}`",
            f"- Input ticket: `{t['body']}`",
            "",
            "| Step | Node | State update |",
            "|---|---|---|",
        ]
        for i, step in enumerate(t["steps"], 1):
            payload = json.dumps(_clean(step["update"]), ensure_ascii=False).replace("|", "\\|")
            lines.append(f"| {i} | `{step['node']}` | `{payload}` |")
        lines += [
            "",
            f"- Checkpoint: `thread_id={t['thread_id']}`; `status={t['status']}`, `tier={t['tier']}`, "
            f"`confidence={t['confidence']}`, `cost_usd={t['cost_usd']}`, `llm_calls={t['llm_calls']}`",
        ]
        if t["decision"]:
            approved = t["decision"] == "approve"
            lines.append(
                f"- Human gate: `POST /approve {{case_id: \"{t['thread_id']}\", approve: {str(approved).lower()}}}` "
                f"→ `{json.dumps(t['decision_response'])}`"
            )
            lines.append(f"- After decision: `status={t['final_status']}`")
            if t["second_decision_error"]:
                lines.append(f"- Second decision: `{t['second_decision_error']}` (API returns HTTP 409)")
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline LangGraph trace demo for the mock client tickets.")
    parser.add_argument(
        "--ticket",
        action="append",
        dest="tickets",
        help=f"ticket id to trace (repeatable). Default: {' '.join(DEFAULT_TICKETS)}",
    )
    parser.add_argument(
        "--decision",
        choices=["approve", "reject"],
        default=None,
        help="override the human decision for any PENDING_APPROVAL ticket",
    )
    parser.add_argument("--no-mermaid", action="store_true", help="hide the graph topology")
    parser.add_argument("--write-doc", metavar="PATH", help="write the markdown trace to PATH instead of printing text")
    args = parser.parse_args(argv)

    pack = load_pack()
    tickets = {t["ticket_id"]: t for t in pack["tickets"]}
    ids = args.tickets or list(DEFAULT_TICKETS)
    missing = [tid for tid in ids if tid not in tickets]
    if missing:
        parser.error(f"unknown ticket id(s): {', '.join(missing)}")

    topology = "" if args.no_mermaid else mermaid_topology(pack["articles"])
    traces = [trace_ticket(tickets[tid], pack["articles"], decision=args.decision) for tid in ids]

    if args.write_doc:
        Path(args.write_doc).write_text(render_markdown(topology, traces), encoding="utf-8")
        print(f"wrote {args.write_doc} ({len(traces)} traces)")
    else:
        print(render_text(topology, traces))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
