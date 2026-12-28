# Observability — Prometheus + Grafana (local, free)

A zero-cost, local observability demo: the API exposes Prometheus metrics at `/metrics`,
Prometheus scrapes them and Grafana is provisioned with an 11-panel operations dashboard.
No Ollama, Postgres or paid service is needed.

![Grafana dashboard](../docs/images/grafana-dashboard.png)

*Real screenshot from the local demo after sending the 28 mock-client tickets 10 times
(280 tickets: 180 `PENDING_APPROVAL`, 70 `ESCALATE`, 30 `BLOCKED_INJECTION`; 170 approved /
10 rejected; simulated LLM cost $7.033 at the example rate).*

## Run the demo

```bash
# Terminal 1 — offline demo API: real FastAPI app + real graph/HITL code against the mock client pack
python -m uvicorn observability.demo_server:app --port 8080

# Terminal 2 — Prometheus + Grafana (Docker)
docker compose -f observability/compose.yaml up -d

# Terminal 3 — drive the 28 mock-client tickets through the API (repeats spread for time-series panels)
python observability/demo_traffic.py --repeats 8 --interval-seconds 4
```

- Grafana: <http://localhost:3001> → dashboard **Agentic RAG Support Platform — Operations**
  (anonymous read-only viewer is enabled for this local demo only)
- Prometheus: <http://localhost:9090> → target `support-agent` (scrapes `host.docker.internal:8080/metrics` every 5s)
- API metrics: <http://localhost:8080/metrics>

Stop with `docker compose -f observability/compose.yaml down` (add `-v` to erase the local data volumes).

## What is measured

| Metric | Type | Labels | Meaning |
|---|---|---|---|
| `support_tickets_total` | counter | `status` | `/resolve` outcomes: `PENDING_APPROVAL`, `ESCALATE`, `BLOCKED_INJECTION` |
| `support_ticket_tiers_total` | counter | `tier` | Triage classifications (`L1`, `L2`, `L3`) |
| `support_approval_decisions_total` | counter | `decision` | Human decisions from `/approve` (`sent`, `blocked`) |
| `support_guardrail_blocks_total` | counter | `reason` | Tickets stopped by the `screen_input` node (`prompt_injection`) |
| `support_llm_cost_usd_total` | counter | — | Simulated LLM cost accrued at the example rate ($0.17/1k tokens) |
| `support_ticket_processing_seconds` | histogram | — | Wall-clock time to run the graph for one `/resolve` request |

The `/metrics` endpoint uses a dedicated Prometheus registry (product metrics only — no process
or runtime collectors), so the exposition is deterministic and testable offline
(`tests/test_metrics_api.py`).

## Dashboard panels (11)

- **Stats:** Tickets processed · Pending approvals (gate) · Escalated · Guardrail blocks (injection) · Human approvals (SENT) · Simulated LLM cost (USD)
- **Breakdowns:** Tickets by gate status (donut) · Tickets by triage tier (bar gauge) · Human decisions (bar gauge)
- **Time series:** Ticket outcomes over time (`rate` per status) · p95 ticket processing time (`histogram_quantile`)

Provisioning lives in `observability/grafana/provisioning/` and `observability/grafana/dashboards/support-agent.json`;
the scrape config is `observability/prometheus/prometheus.yml`.

## Caveats

- **Local demo only.** The compose file enables Grafana anonymous viewer and default admin credentials; do not expose it publicly.
- **Scripted LLM, simulated cost.** The demo validates control flow and instrumentation, not model quality; cost is calculated from token counts at the example rate.
- **Metrics, not LLM traces.** This is Prometheus/Grafana operational telemetry. LLM-trace telemetry (LangSmith/Langfuse/OTel spans across `screen_input → classify_ticket → retrieve_and_draft → score_groundedness`) is a separate optional step; `docs/LANGGRAPH_TRACE.md` shows the graph-level trace today.
- Images are pinned: `prom/prometheus:v2.55.1`, `grafana/grafana:11.4.0`.
