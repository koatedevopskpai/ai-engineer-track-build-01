"""FastAPI surface for the customer-service agent."""
from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel

from agent.graph import get_graph
from agent.hitl import CaseNotFound, CaseNotPending, record_decision, run_with_approval

app = FastAPI(title="AI Customer Service Agent", version="0.2.0")


class Ticket(BaseModel):
    text: str


class Approval(BaseModel):
    case_id: str
    approve: bool


def get_agent_graph():
    """FastAPI dependency for the compiled agent graph (overridden with fakes in tests)."""
    return get_graph()


@app.post("/resolve")
def resolve(ticket: Ticket, graph=Depends(get_agent_graph)):
    return run_with_approval(graph, ticket.text)


@app.post("/approve")
def approve(decision: Approval, graph=Depends(get_agent_graph)):
    try:
        return record_decision(graph, decision.case_id, decision.approve)
    except CaseNotFound:
        raise HTTPException(status_code=404, detail="Unknown case_id")
    except CaseNotPending:
        raise HTTPException(status_code=409, detail="Case is not awaiting approval")


@app.get("/health")
def health():
    return {"status": "ok"}
