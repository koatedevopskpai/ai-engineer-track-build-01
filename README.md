# Observable Support Agent — Agentic RAG Support Platform

[![CI](https://github.com/koatedevopskpai/observable-support-agent/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/koatedevopskpai/observable-support-agent/actions/workflows/ci.yml)

A **reference build of an AI support agent for client delivery, demonstrated on a synthetic client**: a LangGraph
agent (screen input → classify ticket → retrieve and draft → score groundedness → human gate) grounded in the client's own knowledge base,
with guardrails that run before the model, a two-step human approval API, cost logging, tests and CI.

> **Start here — the hiring manager / client view:** [`docs/CASE_STUDY.md`](docs/CASE_STUDY.md)
> — the delivery approach, how the mocked client environment demonstrates it, and the discipline used to take a client use case to a finished product.

## Documents

| Document | Purpose |
|---|---|
| [`docs/CASE_STUDY.md`](docs/CASE_STUDY.md) | The shareable case study: delivery approach, mock client demo, evidence |
| [`docs/BUSINESS_CASE.md`](docs/BUSINESS_CASE.md) | Client business case: functionality added and workflow fit |
| [`docs/PRD.md`](docs/PRD.md) | Product requirements with acceptance criteria |
| [`docs/SUCCESS_CRITERIA.md`](docs/SUCCESS_CRITERIA.md) | Measured success criteria and current status |
| [`mock_client/README.md`](mock_client/README.md) | Synthetic client environment: 16 KB articles, 28 labelled tickets, offline demo |
| [`docs/LANGGRAPH_TRACE.md`](docs/LANGGRAPH_TRACE.md) | Offline LangGraph topology and node-by-node trace for four representative tickets |
| [`observability/README.md`](observability/README.md) | Prometheus `/metrics` + provisioned Grafana dashboard, runnable locally with Docker for free |
| [`evidence/README.md`](evidence/README.md) | What CI proves, what is measured, what remains manual |
| [`SECURITY.md`](SECURITY.md) | OWASP LLM Top 10 mapping, secure-by-design controls, residual risks |

## What it does

A support ticket flows through a LangGraph state machine with a human decision gate:

1. **Screen input (`screen_input`)** — prompt-injection phrases are blocked before any LLM call; PII (emails, card-like numbers) is redacted with `redact_pii` before text reaches the LLM, retrieval or logs.
2. **Classify ticket (`classify_ticket`)** — classifies the ticket L1 / L2 / L3.
3. **Retrieve and draft (`retrieve_and_draft`)** — retrieves grounded context from pgvector and drafts an answer from the knowledge base only.
4. **Score groundedness (`score_groundedness`)** — scores grounding confidence with a deterministic overlap heuristic.
5. **Route (`route_after_groundedness`)** — confidence < 0.70 → `ESCALATE` with full context; otherwise `PENDING_APPROVAL`.
6. **Human decision** — `POST /approve {case_id, approve}` records `SENT` or `BLOCKED`. Nothing is auto-sent.

Cost is recorded per LLM call and returned per request (`cost_usd`).

```
            POST /resolve                        POST /approve {case_id, approve}
                 |                                        |
                 v                                        v
  +-------------------------------------------------------------------+
  |                         FastAPI (api/app.py)                      |
  +-------------------------------------------------------------------+
                 |                                        ^
                 v                                        |
  screen_input --blocked--> BLOCKED_INJECTION             |
    | (redact_pii)                                        |
    v                                                     |
  classify_ticket --> retrieve_and_draft --> score_groundedness
                                                   |        |
                            confidence < 0.70 |--> mark_escalated
                            confidence >= 0.70 |--> mark_pending_approval --+
                                                                             |
                                      approve -> SENT / reject -> BLOCKED <--+
```

| Layer | Location | Role |
|---|---|---|
| Config | `config.py` | Environment-driven settings and LLM factory (`MODEL_PROVIDER`, `OLLAMA_MODEL`) |
| Agent graph | `agent/graph.py` | LangGraph state machine; injectable LLM + retriever; `MemorySaver` checkpointer |
| HITL approval | `agent/hitl.py` | `run_with_approval` (no blocking input) and `record_decision` |
| RAG pipeline | `rag/pipeline.py` | Lazy embedder/DB imports; `ingest`, `retrieve` with injectable fakes |
| Offline retrieval | `rag/offline.py` | Hash-based 384-dim embedder + in-memory retriever for the CI gate and demo |
| Guardrails | `guardrails/security.py` | `redact_pii`, `is_prompt_injection`, `CostLog` — wired into the graph |
| API | `api/app.py` | `POST /resolve`, `POST /approve`, `GET /health` |
| Evals | `evals/` | Live RAGAS faithfulness + answer relevance (manual workflow); prompt A/B script |
| Mock client | `mock_client/` | Synthetic client pack + offline end-to-end demo |

## Try it in 3 minutes (offline, no Ollama or Postgres needed)

```bash
python mock_client/run_demo.py          # 28 labelled tickets through the real graph + HITL code
python mock_client/trace_demo.py        # LangGraph topology + node-by-node trace (offline)
pytest --cov --cov-fail-under=80        # 58 tests + offline regression gate, ~97% coverage
ruff check .
```

The demo prints per-ticket `tier → gate status → final status`, retrieved articles and cost, using a
scripted LLM and the hash-based retriever; `tests/test_mock_client.py` asserts every ticket reaches
its expected outcome (17 `SENT`, 1 `BLOCKED`, 7 `ESCALATE`, 3 `BLOCKED_INJECTION`).

**Demo caveat:** the demo validates control flow (input screening, classification, retrieval, groundedness scoring, routing, approval, cost recording), not
model behaviour; the LLM is scripted. The `$0.7033` figure is a simulated cost at an example rate of
$0.17/1k tokens, not a provider bill.

## Observability — Prometheus + Grafana (local, free)

The API exposes Prometheus metrics at `/metrics`; a one-command local Docker stack provisions
Prometheus and a Grafana dashboard — no Ollama, Postgres or paid service needed.

![Grafana dashboard](docs/images/grafana-dashboard.png)

```bash
python -m uvicorn observability.demo_server:app --port 8080          # offline demo API (scripted LLM)
docker compose -f observability/compose.yaml up -d                    # Prometheus :9090 + Grafana :3001
python observability/demo_traffic.py --repeats 8 --interval-seconds 4 # drive the 28 mock-client tickets
# open http://localhost:3001 → "Agentic RAG Support Platform — Operations"
```

**Metrics:** `support_tickets_total{status}` · `support_ticket_tiers_total{tier}` ·
`support_approval_decisions_total{decision}` · `support_guardrail_blocks_total{reason}` ·
`support_llm_cost_usd_total` · `support_ticket_processing_seconds` (histogram).

**Dashboard (11 panels):** tickets processed · pending approvals · escalated · guardrail blocks ·
human approvals (SENT) · simulated LLM cost · tickets by gate status · tickets by triage tier ·
human decisions · ticket outcomes over time · p95 processing time.

**Caveats:** local demo only (Grafana anonymous viewer enabled; default admin credentials); the LLM
is scripted and cost is simulated at the example rate. This is operational metrics, not LLM-trace
telemetry — see [`docs/LANGGRAPH_TRACE.md`](docs/LANGGRAPH_TRACE.md) for the graph-level trace and
[`observability/README.md`](observability/README.md) for the full walkthrough.

## Status — what is verified

| Claim | Evidence | Status |
|---|---|---|
| 58 offline tests pass | `pytest -q` (Python 3.12) | Verified locally 2026-12-28 |
| Coverage ≥ 80% | 96.74% on `agent`, `api`, `rag`, `guardrails`, `config`, `observability` | Verified locally 2026-12-28 |
| Lint clean | `ruff check .` | Verified locally 2026-12-28 |
| Metrics + Grafana dashboard | `/metrics` Prometheus exposition; 11-panel dashboard provisioned from `observability/`; demo verified locally with Docker (Prometheus target `up`, Grafana dashboard loaded, screenshot above) | Verified locally 2026-12-28 (scripted LLM, simulated cost) |
| Offline regression gate | `tests/test_offline_gate.py`: 30/30 synthetic cases (5 unique queries over 5 documents, lexical hash embedder) — validates gate logic only; **not a retrieval-quality measure** | Verified locally 2026-12-27 |
| Three CI jobs (test, pgvector integration, docker build) | `.github/workflows/ci.yml` | **All 3 green on PR #1** — run [52057046158](https://github.com/koatedevopskpai/observable-support-agent/actions/runs/52057046158) (2026-12-27) |
| pgvector integration query | `tests/test_pipeline.py::test_pgvector_cosine_query_integration` (real `CREATE EXTENSION` + cosine) | Runs in CI `integration` job; skipped locally without DB |
| Guardrails enforced | Injection blocked before LLM; PII redacted before LLM/retrieval; cost logged | Verified by `tests/test_graph.py`, `tests/test_hitl_api.py` |
| Two-step HITL API | `/resolve` → `ESCALATE` or `PENDING_APPROVAL` + `case_id`; `/approve` → `SENT`/`BLOCKED`; unknown → 404 | Verified by `tests/test_hitl_api.py` |
| RAGAS faithfulness | **0.756** measured (llama3.2, 30-case synthetic golden set, judge deepseek-v4-flash via OpenCode Go, 27 Aug 2026) | Below the **0.90** gate — the live gate currently **fails**; see [`evidence/README.md`](evidence/README.md) |
| RAGAS live gate | `.github/workflows/ragas-gate.yml` (`workflow_dispatch` only; needs Ollama + `OPENCODE_API_KEY`) | Manual, not run in CI |

## Quick start — full stack (Docker + Ollama + pgvector)

Prerequisites: Docker, [Ollama](https://ollama.com) with `llama3.2` and `nomic-embed-text`, Python 3.12+.

```bash
ollama pull llama3.2 && ollama pull nomic-embed-text
python generator.py                 # writes golden_set.json (30 cases) + corpus.txt (5 KB entries)
docker compose up --build           # API on :8080, pgvector published on :5432
docker compose exec api python -c "from rag.pipeline import ingest; print(ingest('corpus.txt'))"
```

Run locally without Docker:

```bash
cp env.example .env                 # adjust if needed; never commit real keys
pip install -r requirements.txt
python -m uvicorn api.app:app --reload --port 8080
```

Exercise the agent:

```bash
curl -X POST localhost:8080/resolve -H "Content-Type: application/json" \
  -d '{"text": "How do I reset my password?"}'
# -> {"case_id":"...","status":"PENDING_APPROVAL","tier":"L1","confidence":...,"context":[...],"cost_usd":...,"draft":"..."}

curl -X POST localhost:8080/approve -H "Content-Type: application/json" \
  -d '{"case_id": "<case_id>", "approve": true}'
# -> {"case_id":"...","status":"SENT","approved":true}
```

Load the richer mock-client knowledge base (16 articles) with `python mock_client/load_kb.py`.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `MODEL_PROVIDER` | `ollama` | `ollama` (local/private) or `openai_compatible` (cloud or self-hosted OpenAI-compatible endpoint) |
| `OLLAMA_MODEL` | `llama3.2` | Local generation model |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama endpoint (use `http://host.docker.internal:11434` from Docker) |
| `LLM_BASE_URL` / `LLM_MODEL` / `LLM_API_KEY` | empty | OpenAI-compatible provider settings when `MODEL_PROVIDER=openai_compatible` |
| `OPENCODE_API_KEY` | empty | Judge LLM key for the manual live RAGAS workflow only — **never commit a real key** |
| `PGVECTOR_DSN` | `postgresql://ai:ai@localhost:5432/rag` | Vector store |

All secrets load from `.env` (git-ignored); `env.example` documents every variable with empty keys.
`evals/evaluate.py` also reads `.env` via `python-dotenv`.

## Evaluation — two gates, honestly split

| Gate | Where | What it checks | Current result |
|---|---|---|---|
| **Offline regression gate** | `tests/test_offline_gate.py`, runs on every push | Gate logic and ground checks on the 30-case golden set — 5 unique queries over 5 documents, lexical hash embedder (no model download). **Not a retrieval-quality measure** | **Passing** — 30/30 synthetic cases |
| **Live RAGAS gate** | `evals/evaluate.py`, manual `ragas-gate.yml` workflow | Faithfulness + answer relevance judged by a separate LLM over the golden set; exits non-zero below 0.90 | **Fails as measured** — faithfulness **0.756** (27 Aug 2026); see below |

The offline gate is a regression guard for gate logic only; model and retrieval quality are measured
by the live RAGAS evaluation, not by the 30/30 offline figure.

Measured finding from the build log: with a separate judge LLM (deepseek-v4-flash via OpenCode Go),
local `llama3.2` with the default prompt scored the best faithfulness (**0.756**) — higher than the
cloud model under a strict prompt (0.644, 27 Aug 2026 matrix). The 0.90 gate is **not** currently met;
it stays a manual workflow until retrieval/prompt work closes the gap.

Dependencies: the core stack is in `requirements.txt`; the live evaluation extras (`ragas`, `datasets`,
`python-dotenv`, `langchain-community`) are in `requirements-eval.txt`; the light test/lint stack is in
`requirements-dev.txt`.

## Repository layout

```
agent/            graph.py (LangGraph), hitl.py (two-step human decision)
api/              app.py (FastAPI: /resolve, /approve, /health)
rag/              pipeline.py (pgvector + embedder), offline.py (hash embedder + in-memory retriever)
guardrails/       security.py (redact_pii, is_prompt_injection, CostLog)
evals/            evaluate.py (live RAGAS gate), prompt_ab.py (A/B prompt script)
observability/    Prometheus metrics, Grafana dashboard + provisioning, offline demo API/traffic
mock_client/      synthetic client pack + run_demo.py + trace_demo.py + load_kb.py
tests/            offline unit tests + offline regression gate + mock-client demo tests
config.py         environment settings and LLM factory
generator.py      deterministic golden-set/corpus generator (30 cases, 5 KB entries)
.github/workflows ci.yml (3 jobs), ragas-gate.yml (manual live gate)
docs/             case study, business case, PRD, success criteria, LangGraph trace
evidence/         what CI proves vs what is manual
```

## Limitations and roadmap

- **RAGAS faithfulness 0.756 < 0.90**: closing the gap needs retrieval/prompt work; the gate is manual until then.
- **HITL state and cost logs are in memory** (`MemorySaver`): approvals and cost history reset on restart. Production needs durable storage (Postgres/Redis) and authentication/SSO on the API.
- **`SENT` is a status label**: no outbound message is dispatched; a helpdesk/email connector is deployment work.
- **Confidence is a lexical overlap heuristic**, not a calibrated probability.
- **No auth on the API** yet: keep it local-only until SSO/API keys are added.
- **Model portability**: `MODEL_PROVIDER=openai_compatible` is covered by unit tests with fakes, not by a live run in this build.

## Portfolio context

| Build | Repo | Focus |
|---|---|---|
| Foundation | [`ai-engineer-track`](https://github.com/koatedevopskpai/ai-engineer-track) | Working vertical slice |
| **Support agent** | **[this repo](https://github.com/koatedevopskpai/observable-support-agent)** | **Agentic RAG support platform: guardrails, HITL, tests, CI, evals** |
| Build 02 | [`ai-engineer-track-build-02`](https://github.com/koatedevopskpai/ai-engineer-track-build-02) | Agentic workflow (n8n) + cost/ROI |

## License

MIT — free to use, learn from, and build on.
