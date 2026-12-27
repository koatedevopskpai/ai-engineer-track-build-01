"""LangGraph agent: guard -> triage -> resolve (RAG) -> QA -> human route.

The graph owns orchestration only. The LLM and retriever are injected through
``build_graph`` so the same logic runs against Ollama, an OpenAI-compatible
provider or test fakes. Nothing expensive is constructed at import time.
"""
from __future__ import annotations

from functools import lru_cache
from typing import TypedDict

from langchain_core.prompts import PromptTemplate
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph

from config import get_settings
from guardrails.security import CostLog, block_injection, redact

PROMPT = PromptTemplate.from_template(
    "Answer using ONLY the context. If the context cannot answer, say so and suggest escalation.\n"
    "Context:\n{context}\n\nQuestion: {question}"
)

ROUTE_THRESHOLD = 0.7

# Human-gate statuses returned by the graph and the API.
BLOCKED_INJECTION = "BLOCKED_INJECTION"
ESCALATE = "ESCALATE"
PENDING_APPROVAL = "PENDING_APPROVAL"
SENT = "SENT"
BLOCKED = "BLOCKED"


class State(TypedDict, total=False):
    ticket: str
    blocked: bool
    tier: str
    context: list
    draft: str
    confidence: float
    status: str
    cost_usd: float
    model: str


def qa(state: State) -> dict:
    """Grounding heuristic: does the draft reuse context words?"""
    ctx_words = set(" ".join(state["context"]).lower().split())
    draft_words = set(state["draft"].lower().split())
    overlap = len(ctx_words & draft_words) / max(1, len(draft_words))
    return {"confidence": min(1.0, overlap + 0.4)}


def route(state: State) -> str:
    """Conditional edge: escalate low-confidence drafts, otherwise request approval."""
    return "escalate" if state["confidence"] < ROUTE_THRESHOLD else "approve"


def _usage(response, prompt: str) -> tuple[int, int]:
    """Return (tokens_in, tokens_out), falling back to word counts for fake LLMs."""
    meta = getattr(response, "usage_metadata", None) or {}
    tokens_in = meta.get("input_tokens") or len(prompt.split())
    tokens_out = meta.get("output_tokens") or len(str(getattr(response, "content", "")).split())
    return int(tokens_in), int(tokens_out)


def build_graph(llm, retriever=None, cost_log=None, model_name: str | None = None, checkpointer=None):
    """Compile the agent graph with injected LLM, retriever and cost log."""
    if retriever is None:
        from rag.pipeline import retrieve as retriever
    cost_log = cost_log if cost_log is not None else CostLog()
    model = model_name or get_settings().model_name

    def _record(response, prompt: str, state: State) -> float:
        tokens_in, tokens_out = _usage(response, prompt)
        cost = cost_log.record(model, tokens_in, tokens_out)
        return round(state.get("cost_usd", 0.0) + cost, 6)

    def guard(state: State) -> dict:
        ticket = state["ticket"]
        if block_injection(ticket):
            return {"blocked": True, "status": BLOCKED_INJECTION, "ticket": "", "cost_usd": 0.0}
        return {"blocked": False, "ticket": redact(ticket), "cost_usd": 0.0}

    def after_guard(state: State) -> str:
        return "blocked" if state.get("blocked") else "continue"

    def triage(state: State) -> dict:
        prompt = f"Return only one of L1/L2/L3 for: {state['ticket']}"
        response = llm.invoke(prompt)
        return {"tier": response.content.strip(), "cost_usd": _record(response, prompt, state)}

    def resolve(state: State) -> dict:
        ctx = retriever(state["ticket"], k=3)
        prompt = PROMPT.format(context="\n\n".join(ctx), question=state["ticket"])
        response = llm.invoke(prompt)
        return {
            "context": ctx,
            "draft": response.content,
            "cost_usd": _record(response, prompt, state),
        }

    def mark_escalate(state: State) -> dict:
        return {"status": ESCALATE}

    def mark_pending(state: State) -> dict:
        return {"status": PENDING_APPROVAL}

    g = StateGraph(State)
    g.add_node("guard", guard)
    g.add_node("triage", triage)
    g.add_node("resolve", resolve)
    g.add_node("qa", qa)
    g.add_node("escalate", mark_escalate)
    g.add_node("pending_approval", mark_pending)
    g.set_entry_point("guard")
    g.add_conditional_edges("guard", after_guard, {"blocked": END, "continue": "triage"})
    g.add_edge("triage", "resolve")
    g.add_edge("resolve", "qa")
    g.add_conditional_edges("qa", route, {"escalate": "escalate", "approve": "pending_approval"})
    g.add_edge("escalate", END)
    g.add_edge("pending_approval", END)
    return g.compile(checkpointer=checkpointer or MemorySaver())


# Shared checkpointer so /approve can find a pending case by its thread id (= case_id).
checkpointer = MemorySaver()


@lru_cache(maxsize=1)
def get_graph():
    """Lazily build the default graph (configured LLM + pgvector retrieval)."""
    from config import build_llm
    from rag.pipeline import retrieve

    return build_graph(build_llm(), retrieve, checkpointer=checkpointer)
