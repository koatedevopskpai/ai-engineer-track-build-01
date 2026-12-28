"""Prometheus metrics for the support-agent API.

A dedicated registry keeps the /metrics exposition focused on product signals
(no process/runtime collectors) and deterministic in tests. No external
infrastructure is needed to record or scrape them.
"""
from __future__ import annotations

from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest

REGISTRY = CollectorRegistry()

TICKETS = Counter(
    "support_tickets_total",
    "Tickets processed by the agent, labelled by gate status.",
    ["status"],
    registry=REGISTRY,
)
TIERS = Counter(
    "support_ticket_tiers_total",
    "Tickets classified by triage tier.",
    ["tier"],
    registry=REGISTRY,
)
APPROVALS = Counter(
    "support_approval_decisions_total",
    "Human decisions recorded on pending cases.",
    ["decision"],
    registry=REGISTRY,
)
GUARDRAIL_BLOCKS = Counter(
    "support_guardrail_blocks_total",
    "Tickets stopped by the screen_input node before any LLM call.",
    ["reason"],
    registry=REGISTRY,
)
LLM_COST = Counter(
    "support_llm_cost_usd_total",
    "Simulated LLM cost accrued (USD at the example rate in guardrails.security.CostLog).",
    registry=REGISTRY,
)
GRAPH_SECONDS = Histogram(
    "support_ticket_processing_seconds",
    "Wall-clock time to run the graph for one /resolve request.",
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
    registry=REGISTRY,
)


def record_resolution_metrics(result: dict, elapsed_seconds: float) -> None:
    """Record the outcome of one /resolve request."""
    status = str(result.get("status", "UNKNOWN"))
    TICKETS.labels(status=status).inc()
    tier = result.get("tier")
    if tier:
        TIERS.labels(tier=str(tier)).inc()
    if status == "BLOCKED_INJECTION":
        GUARDRAIL_BLOCKS.labels(reason="prompt_injection").inc()
    cost = float(result.get("cost_usd") or 0.0)
    if cost > 0:
        LLM_COST.inc(cost)
    GRAPH_SECONDS.observe(max(0.0, float(elapsed_seconds)))


def record_approval_decision(status: str) -> None:
    """Record one human approval decision (SENT or BLOCKED)."""
    APPROVALS.labels(decision=status.lower()).inc()


def render_metrics() -> bytes:
    """Return the Prometheus text exposition for this registry."""
    return generate_latest(REGISTRY)
