# Success Criteria — Agentic RAG Support Platform

Status as of 2026-12-28 on branch `feat/tests-and-ci` (PR #1 open; CI green on commit `021f9bc`, run 52057046158).

## A. Delivery and evidence criteria (this release)

| # | Criterion | Baseline | Target | Evidence | Status |
|---|---|---|---|---|---|
| 1 | Every README claim resolves to code, a test or a dated measured number | 8 gaps | 0 | README + `evidence/README.md` claim map | Met |
| 2 | Automated tests | 0 | ≥ 30 passing | `pytest -q` → 58 passed, 1 skipped | Met |
| 3 | Coverage floor | not measured | ≥ 80% | `--cov-fail-under=80` → 96.74% | Met |
| 4 | Tests run offline (no network, Ollama, Postgres) | not importable without them | 100% of unit suite | `test` CI job has no services | Met — `test` job passed on PR #1 (run 52057046158) |
| 5 | Offline regression gate | none | Gate passes on every push — an offline regression check only (30 synthetic cases: 5 unique queries over 5 documents, lexical hash embedder); **not a retrieval-quality measure** | `tests/test_offline_gate.py` → 30/30 synthetic cases | Met |
| 6 | CI jobs | 0 workflows | 3 green: `test`, `integration` (pgvector), `docker` | `.github/workflows/ci.yml` | Met — all 3 jobs green on PR #1 (run 52057046158) |
| 7 | CI catches regressions | n/a | Breaking a guardrail or the 0.70 threshold turns CI red | Throwaway commit on PR | Not yet performed |
| 8 | Guardrails enforced | dead code | Injection blocked before LLM; PII redacted; cost logged and returned | `tests/test_guardrails.py`, `test_graph.py`, `test_hitl_api.py` | Met |
| 9 | Non-blocking two-step HITL | `/resolve` blocked on stdin | `/resolve` → `ESCALATE` or `PENDING_APPROVAL` + `case_id`; `/approve` → `SENT`/`BLOCKED`; unknown → 404 | `tests/test_hitl_api.py` | Met |
| 10 | Honest documentation | "production-hardened"; gate misattributed; numbering wrong | "reference build"; faithfulness 0.756 and failing 0.90 gate stated; numbering/env wording fixed | README, `evidence/README.md` | Met |
| 11 | Time and cost | — | ≤ 4 hours, $0 spend | No cloud/LLM calls in required path | Met ($0) |

## B. Product / client workflow criteria (from `docs/BUSINESS_CASE.md` §7)

| # | Criterion | Reference-build value | Target | Status |
|---|---|---|---|---|
| 12 | Answer faithfulness (RAGAS) | 0.756 (llama3.2, 30-case synthetic set, 27 Aug 2026) | ≥ 0.90 | **Not met** — explicit non-goal of this release |
| 13 | AI replies sent without human approval | 0 (by design) | 0 always | Met by design + tests |
| 14 | Injection attempts reaching the LLM | 0 / 3 blocked in mock client | 0 always | Met |
| 15 | PII reaching LLM / retrieval / logs | 0 in tests | 0 always | Met |
| 16 | Mock-client tickets reaching expected outcome | 28 / 28 | 28 / 28 | Met (`mock_client/run_demo.py`) — validates control flow (input screening, classification, retrieval, groundedness scoring, routing, approval, cost recording), not model behaviour; the LLM is scripted |
| 17 | Escalation rate, approved-without-edit rate, time to first response, handle time, cost per ticket | Not baselined (synthetic only) | Agreed with client during pilot | Open — needs a client pilot |
| 18 | Operational observability | None | Prometheus `/metrics` (6 product metrics) + provisioned 11-panel Grafana dashboard, local free Docker demo | Met — verified locally 2026-12-28 (Docker; scripted LLM, simulated cost; `observability/`, `docs/images/grafana-dashboard.png`) |

## C. Explicitly out of scope for this release

- Reaching ≥ 0.90 RAGAS faithfulness.
- Dispatching real messages (`SENT` is a recorded status).
- Durable approval/cost storage, API authentication/SSO, helpdesk connectors, reviewer UI.
- Cloud deployment.

## Definition of done for the PR

1. Local: `ruff check .` clean, `pytest --cov --cov-fail-under=80` passes offline, `python mock_client/run_demo.py` exits 0.
2. Push `feat/tests-and-ci`, open PR; all three CI jobs green.
3. Negative test: break guardrail or threshold on a throwaway commit → CI red → revert.
4. README status table updated with the CI run result; merge is the owner's decision.
