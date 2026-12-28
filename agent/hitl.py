"""Human-in-the-loop decision layer over the LangGraph agent.

There is no blocking console prompt: /resolve returns ESCALATE or
PENDING_APPROVAL with a case_id (the graph thread id, checkpointed by
MemorySaver) and /approve records SENT or BLOCKED against that case.
"""
from __future__ import annotations

import uuid

from agent.graph import BLOCKED, BLOCKED_INJECTION, PENDING_APPROVAL, SENT


class CaseNotFound(LookupError):
    """No checkpointed case exists for the supplied case_id."""


class CaseNotPending(RuntimeError):
    """The case is not awaiting a human decision."""


def _thread_config(case_id: str) -> dict:
    return {"configurable": {"thread_id": case_id}}


def _load_case_values(graph, case_id: str) -> dict:
    snapshot = graph.get_state(_thread_config(case_id))
    return dict(getattr(snapshot, "values", None) or {})


def run_with_approval(graph, ticket: str, thread_id: str | None = None) -> dict:
    """Run one ticket through the graph and return the human-gate status."""
    case_id = thread_id or str(uuid.uuid4())
    result = graph.invoke({"ticket": ticket}, config=_thread_config(case_id))
    status = result.get("status")
    payload = {
        "case_id": case_id,
        "status": status,
        "tier": result.get("tier"),
        "confidence": result.get("confidence"),
        "context": result.get("context", []),
        "cost_usd": round(float(result.get("cost_usd", 0.0)), 6),
    }
    if status == BLOCKED_INJECTION:
        return payload
    payload["draft"] = result.get("draft", "")
    return payload


def record_decision(graph, case_id: str, approve: bool) -> dict:
    """Persist a human decision for a pending case as SENT (approved) or BLOCKED (rejected)."""
    values = _load_case_values(graph, case_id)
    if not values:
        raise CaseNotFound(case_id)
    if values.get("status") != PENDING_APPROVAL:
        raise CaseNotPending(case_id)
    new_status = SENT if approve else BLOCKED
    graph.update_state(_thread_config(case_id), {"status": new_status})
    return {"case_id": case_id, "status": new_status, "approved": bool(approve)}
