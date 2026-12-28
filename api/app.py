"""FastAPI surface for the customer-service agent."""
from __future__ import annotations

import time

from fastapi import Depends, FastAPI, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST
from pydantic import BaseModel

from agent.graph import get_graph
from agent.hitl import CaseNotFound, CaseNotPending, record_decision, run_with_approval
from observability.metrics import record_approval_decision, record_resolution_metrics, render_metrics

app = FastAPI(title="AI Customer Service Agent", version="0.3.0")


class Ticket(BaseModel):
    text: str


class Approval(BaseModel):
    case_id: str
    approve: bool


def get_agent_graph():
    """FastAPI dependency for the compiled agent graph (overridden with fakes in tests)."""
    return get_graph()


@app.post("/resolve")
def resolve_ticket(ticket: Ticket, graph=Depends(get_agent_graph)):
    started = time.perf_counter()
    result = run_with_approval(graph, ticket.text)
    record_resolution_metrics(result, time.perf_counter() - started)
    return result


@app.post("/approve")
def approve_ticket(decision: Approval, graph=Depends(get_agent_graph)):
    try:
        result = record_decision(graph, decision.case_id, decision.approve)
    except CaseNotFound:
        raise HTTPException(status_code=404, detail="Unknown case_id")
    except CaseNotPending:
        raise HTTPException(status_code=409, detail="Case is not awaiting approval")
    record_approval_decision(result["status"])
    return result


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.get("/metrics", include_in_schema=False)
def get_metrics():
    """Prometheus text exposition (product metrics only; see observability/metrics.py)."""
    return Response(content=render_metrics(), media_type=CONTENT_TYPE_LATEST)
