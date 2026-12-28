# Security and Secure-by-Design Mapping

**Scope:** the Observable Support Agent reference build (LangGraph + FastAPI + pgvector).
**Evidence reviewed:** 2026-12-28.
**Status:** reference/portfolio implementation on synthetic data. This is not a certified
production system; this document maps what is implemented and tested to recognised
frameworks and states the residual gaps explicitly.

## Assets and trust boundaries

| Asset | Where it lives | Boundary / control |
|---|---|---|
| Ticket text (may contain PII) | request body → graph state (`ticket`) | `screen_input` node: prompt-injection check then `redact_pii` before any LLM, retrieval or log |
| LLM prompts and responses | `agent/graph.py` (`classify_ticket`, `retrieve_and_draft`) | fixed graph; no tools or autonomous actions; cost logged per call |
| Knowledge base / retrieved context | `pgvector` via `rag/pipeline.py` (synthetic 16-article mock pack) | local/synthetic data; retrieval is read-only |
| Draft reply | `draft` state field | returned to the requester for review only; `SENT` requires `POST /approve` |
| Human decision and case checkpoint | `agent/hitl.py`, `MemorySaver` | two-step `/resolve` → `/approve`; process-local, resets on restart |
| Metrics | `/metrics` (`observability/metrics.py`) | labels are fixed low-cardinality enums (`status`, `tier`, `decision`, `reason`); no ticket text or PII |

Untrusted inputs: ticket text, the local knowledge base, model output. Trusted: deterministic
Python/Pydantic control code, tests and CI.

## OWASP Top 10 for LLM Applications (2025)

| ID | Risk | Status | Implemented control / evidence | Residual gap |
|---|---|---|---|---|
| LLM01 | Prompt Injection | **Partial** | `is_prompt_injection()` in `guardrails/security.py` runs in `screen_input` before any LLM call; `tests/test_graph.py::test_graph_blocks_injection_before_any_llm_call` asserts **zero LLM/retrieval calls** and `tests/test_hitl_api.py::test_injection_is_blocked_and_llm_is_never_called` exercises the API; prompt says answer from context only | Phrase-list detection only — bypassable by paraphrasing/encoding; no classifier or instruction hierarchy; indirect injection via knowledge-base documents is not filtered |
| LLM02 | Sensitive Information Disclosure | **Partial** | `redact_pii()` removes email addresses and hyphenated card-like numbers before LLM, retrieval and response; `tests/test_graph.py::test_graph_redacts_pii_before_llm_and_retrieval`, `tests/test_hitl_api.py::test_pii_is_redacted_before_reaching_the_llm` | Regex scope is narrow (no names, phones, addresses, API keys); no output DLP; in-memory `MemorySaver` checkpoint retains redacted state only in process memory |
| LLM03 | Supply Chain | **Gap** | Dependencies are separated into `requirements.txt`, `requirements-dev.txt`, `requirements-eval.txt`; CI builds in a clean Python 3.12 environment | Not hash-pinned; no SBOM, dependency vulnerability scan or image signing; add `pip-audit`/SBOM in CI |
| LLM04 | Data and Model Poisoning | **N/A / Gap** | Knowledge base is a synthetic, repository-local fixture (`mock_client/articles.jsonl`, `generator.py`); no external ingestion | If a live knowledge base is added, provenance, review and write-access controls are required |
| LLM05 | Improper Output Handling | **Mitigated** | Model output is only stored as `draft` and returned for review; `SENT` requires a separate `POST /approve`; no outbound send, shell, SQL or HTML execution exists; `tests/test_hitl_api.py` covers approve/reject/conflict paths | The draft is still shown to a human; downstream connector must treat it as untrusted text |
| LLM06 | Excessive Agency | **Mitigated** | Fixed deterministic graph, no tool-calling and no write tools; confidence < 0.70 escalates; nothing is auto-sent; `/approve` is a separate two-step action; `tests/test_naming.py` pins the explicit node set | The API is not authenticated in this reference build (local-only); a real deployment must put identity/authorisation in front and scope who may approve |
| LLM07 | System Prompt Leakage | **Partial** | The prompt contains no secrets or credentials; injection phrases are screened before the model sees ticket text; no tool access | No explicit leakage test or output filter; a successful injection could still elicit prompt text (low impact here) |
| LLM08 | Vector and Embedding Weaknesses | **Partial** | Retrieval is read-only over a synthetic 16-article pack; offline CI uses a deterministic hash embedder; groundedness scored after retrieval; `tests/test_offline_gate.py` exercises the gate | No tenant isolation, document-level access control, embedding provenance or poisoning detection; production requires per-tenant filters and index access controls |
| LLM09 | Misinformation | **Partial** | Deterministic overlap groundedness score; below `ROUTE_THRESHOLD = 0.70` returns `ESCALATE` with context; human approval gate; `tests/test_graph.py`, `tests/test_hitl_api.py`; README/evidence disclose measured RAGAS faithfulness **0.756 vs a 0.90 target** (not met) | Groundedness is a lexical heuristic, not calibrated truth; the 0.90 RAGAS gate is manual and currently below target |
| LLM10 | Unbounded Consumption | **Partial** | Per-request cost logged (`cost_usd`) and exposed as `support_llm_cost_usd_total`; each ticket makes exactly two LLM calls (classification + drafting); `tests/test_metrics_api.py` checks cost/metrics | No API authentication, rate limits, per-user quotas or global budget cap; add gateway throttling and token ceilings before exposure |

## Additional controls evidenced in the repository

- **Deterministic control spine:** input screening, routing, approval status and cost recording are plain Python; the model is only used for classification and drafting (`agent/graph.py`).
- **Human-in-the-loop by construction:** `POST /resolve` returns `PENDING_APPROVAL` or `ESCALATE` with a `case_id`; `POST /approve` records `SENT` or `BLOCKED`; unknown/decided cases return 404/409 (`tests/test_hitl_api.py`).
- **Bounded, validated change:** `tests/test_naming.py` enforces intent-based node names; CI runs ruff, 58 tests at an 80% coverage floor (96.74% measured), a real pgvector integration job and a Docker build.
- **Observability without sensitive labels:** Prometheus counters/histogram use only fixed label values; the local Grafana dashboard is a demo.
- **Local-first / offline mode:** `.env.example` documents variables with empty keys; secrets are read from the environment; the offline demo uses a scripted LLM and hash embedder.

## NIST AI RMF 1.0 alignment (informative)

| Function | Evidence |
|---|---|
| GOVERN | README limits, evidence index, honest residual-risk disclosures, human approval accountability |
| MAP | This threat model; synthetic client profile and trust boundaries; explicit out-of-scope list |
| MEASURE | Unit/API tests, offline retrieval/grounding gate, CI, measured RAGAS baseline (0.756, disclosed as below target) |
| MANAGE | `screen_input`, `redact_pii`, escalation below 0.70, human `/approve` gate, conflict handling, deterministic routing and escalation |

## ISO/IEC 27001:2022 alignment pointers (not certified)

Informative pointers only: **A.5.15** access control (approval gating; API auth is a gap),
**A.8.12** data leakage prevention (`redact_pii`), **A.8.15/A.8.16** logging and monitoring
(stage status counts, Prometheus metrics — no ticket content in labels), **A.8.25/A.8.31**
secure development and separated test environments (CI jobs, pytest coverage floor), **A.5.34**
privacy (synthetic data, PII redaction).

## Known gaps and next steps

1. Add authentication, authorization and rate limiting to `/resolve` and `/approve` (out of scope for the local reference build).
2. Replace phrase-list injection screening with a layered control (classifier + instruction separation + retrieval-document scanning).
3. Extend PII handling beyond regex (names, phone numbers, secrets) and add output scanning before any connector sends text.
4. Add dependency/SBOM/image scanning (LLM03) and index-level access controls / poisoning checks (LLM08) before using real data.
5. Re-run the live RAGAS evaluation and either close the gap to 0.90 or keep it clearly labelled as a known limitation.
