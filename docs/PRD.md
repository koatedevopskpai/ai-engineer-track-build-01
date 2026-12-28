# Product Requirements Document — Agentic RAG Support Platform

Version 0.2 (reference build) · Status: implemented and verified by tests/CI on branch `feat/tests-and-ci`

## 1. Summary

A reference build of an agentic RAG support assistant: `screen_input → classify_ticket → retrieve_and_draft → score_groundedness → route_after_groundedness → human decision`. This release makes the agent safe by default, testable without infrastructure, observable per request, and verifiable in CI, demonstrated end to end on a synthetic client environment.

## 2. Users

| User | Need |
|---|---|
| **Support agent / reviewer** | Review grounded drafts, approve (`SENT`) or reject (`BLOCKED`); never auto-send |
| **Specialist** | Receive escalated cases with the draft, context, tier and confidence attached |
| **Developer / operator** | Run the API locally, configure the LLM provider, run fast offline tests |
| **Reader (hiring manager / client)** | Verify that every claim resolves to code, a test or a measured number |

## 3. Goals and non-goals

**Goals**
- G1 — Importing and testing the code requires no Ollama, no Postgres, no network.
- G2 — Guardrails are enforced on every request before any LLM call.
- G3 — Two-step human approval: `PENDING_APPROVAL` → `SENT` / `BLOCKED`; low confidence → `ESCALATE`.
- G4 — Offline regression gate in CI (gate logic only; not a retrieval-quality measure); live RAGAS gate kept honest and manual.
- G5 — Documentation and mock client environment demonstrate the workflow and its boundaries.

**Non-goals for this release**
- Reaching the 0.90 RAGAS faithfulness gate (measured 0.756; needs retrieval/prompt work).
- Real outbound ticket dispatch, persistent approval storage, API authentication/SSO, helpdesk connectors.
- Live LLM calls in CI or any paid cloud call in the required path.

## 4. Functional requirements

| ID | Requirement | Acceptance criteria | Where |
|---|---|---|---|
| FR-1 | Environment-driven configuration | `MODEL_PROVIDER`, `OLLAMA_MODEL`, `OLLAMA_BASE_URL`, `PGVECTOR_DSN`, `LLM_*` read in `config.py`; no hardcoded model in graph code | `config.py`, `tests/test_config.py` |
| FR-2 | Lazy, injectable RAG pipeline | Importing `rag.pipeline` does no I/O; `retrieve(query, k, embed, conn_factory)` and `ingest(path, embed, conn_factory)` accept fakes; connections always closed | `rag/pipeline.py`, `tests/test_pipeline.py` |
| FR-3 | Graph built on demand | `build_graph(llm, retriever, cost_log, model_name, checkpointer)`; `get_graph()` is lazy; no LLM is constructed at import | `agent/graph.py`, `tests/test_graph.py` |
| FR-4 | Prompt-injection blocking | Ticket with an injection phrase returns `BLOCKED_INJECTION`; LLM calls = 0; retrieval calls = 0; `cost_usd` = 0 | `agent/graph.py::screen_input`, `tests/test_graph.py`, `tests/test_hitl_api.py` |
| FR-5 | PII redaction | Emails and hyphenated card-like numbers replaced with `[REDACTED]` before LLM, retrieval and response | `agent/graph.py::screen_input`, `tests/test_guardrails.py`, `tests/test_hitl_api.py` |
| FR-6 | Cost logging | Every LLM call recorded via `CostLog.record()`; per-request `cost_usd` returned | `agent/graph.py::_record`, `tests/test_guardrails.py`, `tests/test_graph.py` |
| FR-7 | Triage | Ticket classified L1 / L2 / L3 by the configured LLM; tier returned in the response | `agent/graph.py::classify_ticket`, `tests/test_mock_client.py` |
| FR-8 | Confidence and routing | `score_groundedness` overlap heuristic (`min(1.0, overlap + 0.4)`); confidence < 0.70 → `ESCALATE`, ≥ 0.70 → `PENDING_APPROVAL` | `agent/graph.py::score_groundedness`, `route_after_groundedness`, `tests/test_graph.py` |
| FR-9 | Two-step HITL API | `POST /resolve {text}` → `ESCALATE` or `PENDING_APPROVAL` + `case_id`; `POST /approve {case_id, approve}` → `SENT`/`BLOCKED`; unknown `case_id` → 404; decided or non-pending case → 409; no `input()` in server path | `agent/hitl.py`, `api/app.py`, `tests/test_hitl_api.py` |
| FR-10 | Offline regression gate | Hash-based 384-dim embedder over the 30-case golden set (5 unique queries over 5 documents): rank-1 hit rate ≥ 0.90 and grounding checks; runs on every push. An offline regression check only, **not a retrieval-quality measure** | `rag/offline.py`, `tests/test_offline_gate.py` |
| FR-11 | CI pipeline | `test` (ruff + pytest + coverage ≥ 80%), `integration` (pgvector service, real `CREATE EXTENSION` + cosine query), `docker` (build only); manual `ragas-gate.yml` for the live 0.90 gate | `.github/workflows/ci.yml`, `ragas-gate.yml` |
| FR-12 | Mock client environment | 16 KB articles, 28 labelled tickets, triage rubric, knowledge-base gaps; offline demo reaches expected outcomes for every ticket | `mock_client/`, `tests/test_mock_client.py` |
| FR-13 | Accurate docs and packaging | Requirements split (`requirements.txt`, `requirements-dev.txt`, `requirements-eval.txt`); compose publishes Postgres 5432 with consistent DSN and Ollama host wiring; README status table; `evals/prompt_ab.py` renamed so pytest does not collect it | repo root, `docs/`, `evidence/` |
| FR-14 | Operational observability | `GET /metrics` exposes 6 Prometheus product metrics via a dedicated registry; `/resolve` and `/approve` update them; Grafana dashboard + Prometheus scrape config provisioned in `observability/`; local offline demo verified | `observability/`, `api/app.py`, `tests/test_metrics_api.py` |

## 5. Non-functional requirements

- Python 3.12 (matches `Dockerfile`); `requires-python >= 3.11`.
- Tests are deterministic and offline; no network, Ollama or Postgres in the unit suite.
- `ruff check .` clean; coverage floor 80% (currently 96.31%).
- No secrets in the repo; `env.example` ships empty keys.
- Behaviour preserved for classification, retrieval/drafting, groundedness scoring and the 0.70 threshold.

## 6. Interfaces

| Endpoint | Request | Response |
|---|---|---|
| `POST /resolve` | `{"text": "<ticket>"}` | `case_id`, `status` (`BLOCKED_INJECTION` / `ESCALATE` / `PENDING_APPROVAL`), `tier`, `confidence`, `context`, `draft` (except blocked), `cost_usd` |
| `POST /approve` | `{"case_id": "...", "approve": true}` | `case_id`, `status` (`SENT` / `BLOCKED`), `approved`; 404 unknown case; 409 not pending |
| `GET /health` | — | `{"status": "ok"}` |

**Agent state:** `ticket, blocked, tier, context, draft, confidence, status, cost_usd`; checkpointed by `MemorySaver` with `thread_id = case_id`.

## 7. Release criteria

1. `pytest --cov --cov-fail-under=80` passes offline; `ruff check .` clean.
2. All three CI jobs green on the PR; a broken guardrail or threshold turns CI red.
3. `python mock_client/run_demo.py` exits 0 with 28/28 expected outcomes.
4. README states measured faithfulness 0.756 and that the 0.90 RAGAS gate is not met.
