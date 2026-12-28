# Evidence — what is verified and what is manual

Last updated: 2026-12-28 (branch `feat/tests-and-ci`, PR #1)

## Verified locally (Python 3.12.15, Windows, offline — no Ollama, no Postgres, no network)

| Check | Command | Result |
|---|---|---|
| Unit + offline gate + mock-client + trace + metrics tests | `pytest -q` | **58 passed, 1 skipped** (skipped = pgvector integration test, no DB locally) |
| Coverage floor 80% | `pytest --cov --cov-fail-under=80` | **96.74%** on `agent`, `api`, `rag`, `guardrails`, `config`, `observability` |
| Lint | `ruff check .` | **All checks passed** |
| Offline regression gate | `tests/test_offline_gate.py` | 30/30 synthetic cases — **5 unique queries over 5 documents, lexical hash embedder**. An offline regression gate that validates the gate logic; **not a retrieval-quality measure** |
| Mock client demo | `python mock_client/run_demo.py` | **28 tickets: SENT 17, BLOCKED 1, ESCALATE 7, BLOCKED_INJECTION 3** — all expected outcomes met. The demo validates control flow (input screening, classification, retrieval, groundedness scoring, routing, approval, cost recording), not model behaviour; the LLM is scripted. `$0.7033` is a simulated cost at an example rate of $0.17/1k tokens |
| LangGraph trace demo | `python mock_client/trace_demo.py` | Topology from `draw_mermaid()` plus node-by-node steps for four tickets: TKT-1001 `SENT`, TKT-2006 `BLOCKED`, TKT-3002 `ESCALATE`, TKT-4001 `BLOCKED_INJECTION`; sample committed at `docs/LANGGRAPH_TRACE.md`. Scripted LLM — validates control flow only |
| Metrics + Grafana demo | `pytest tests/test_metrics_api.py`; `observability/` | `/metrics` exposes 6 Prometheus product metrics (100% coverage of `observability/metrics.py`); Grafana dashboard with 11 panels provisioned; verified locally with Docker 2026-12-28 (Prometheus target `up`, dashboard loaded, screenshot `docs/images/grafana-dashboard.png`). Scripted LLM, simulated cost — control flow and instrumentation only |

Model and retrieval quality are measured separately by the live RAGAS evaluation (below), not by the offline regression gate.

## What CI proves once the branch is pushed

| Job | Workflow | Proves |
|---|---|---|
| `test` | `.github/workflows/ci.yml` | Python 3.12 clean install from `requirements-dev.txt`; `ruff check .`; `pytest --cov --cov-fail-under=80` with **no services and no network** |
| `integration` | `.github/workflows/ci.yml` | Real `pgvector/pgvector:pg16`: `CREATE EXTENSION vector`, vector insert and cosine (`<=>`) query |
| `docker` | `.github/workflows/ci.yml` | `docker build` succeeds (smoke only, no push) |

Status: **all three jobs passed on PR #1** for commit `021f9bc` — run [52057046158](https://github.com/koatedevopskpai/observable-support-agent/actions/runs/52057046158) (push run 52057029325 also green), 2026-12-27. Docs-only follow-up commits re-run the same workflow without changing the code.

## What is manual / not run in this build

| Item | Why | How it is handled |
|---|---|---|
| Live RAGAS faithfulness gate (≥ 0.90) | Needs Ollama (`llama3.2`, `nomic-embed-text`), pgvector and `OPENCODE_API_KEY` | `evals/evaluate.py`; manual `ragas-gate.yml` (`workflow_dispatch`) |
| Measured RAGAS result | Faithfulness **0.756** (llama3.2, 30-case synthetic golden set, deepseek-v4-flash judge via OpenCode Go, 27 Aug 2026) | Stated openly; **below** the 0.90 gate, which currently fails |
| Live Ollama generation through `/resolve` | No Ollama in the test environment | Unit-tested with fake LLMs; run locally with `docker compose up --build` |
| Live `openai_compatible` provider | No paid cloud call in the required path | Covered by unit tests with a fake `ChatOpenAI`; configure via `MODEL_PROVIDER=openai_compatible` |
| `docker compose up` end-to-end | Uses host Ollama via `host.docker.internal:11434` | Documented in `docker-compose.yml` and README |

## Claim-to-evidence map

| README / CV claim | Evidence |
|---|---|
| "LangGraph agent flow (`classify_ticket → retrieve_and_draft → score_groundedness`) with pgvector-grounded retrieval and conditional routing" | `agent/graph.py`; `tests/test_graph.py`; `tests/test_pipeline.py` |
| "Human-in-the-loop approval" | `agent/hitl.py`, `POST /approve`; `tests/test_hitl_api.py` (PENDING_APPROVAL → SENT/BLOCKED, 404, 409) |
| "Guardrails with prompt-injection blocking" | `is_prompt_injection()` called in graph `screen_input` node; `tests/test_guardrails.py`, `tests/test_graph.py`, `tests/test_hitl_api.py`; 3 injection tickets blocked in `mock_client/run_demo.py` |
| "PII redaction" | `redact_pii()` before LLM/retrieval; `tests/test_hitl_api.py::test_pii_is_redacted_before_reaching_the_llm` |
| "Cost logging" | `CostLog.record()` after each LLM call; `cost_usd` returned per request; cost asserted in `tests/test_graph.py`, `tests/test_hitl_api.py` |
| "RAGAS evaluation gate (≥ 90%)" | **Not met.** Measured faithfulness 0.756; 0.90 gate lives in `evals/evaluate.py` and the manual `ragas-gate.yml`; the deterministic offline gate passes in CI |
| "CI-ready structure" | `.github/workflows/ci.yml` (test, integration, docker) |
