# Case Study — Agentic RAG Support Platform

*A shareable view of the repo for recruiters, hiring managers and clients.*

## The short version

This repo is **a reference build of the delivery approach I would take** to move a client's AI use case from problem to a governed, verifiable product. It is demonstrated on a synthetic client, **Example Cloud Ltd**, so everything can be run end to end without real data.

The delivery approach is the product: a repeatable way to translate a client's workflow into an AI agent that is grounded in their knowledge, safe by default, accountable to a human, and measured by evidence rather than opinion.

## The delivery approach — seven stages

| Stage | What I do | What the repo shows |
|---|---|---|
| **1. Frame the use case** | Business case, target workflow, KPIs, boundaries | [`BUSINESS_CASE.md`](BUSINESS_CASE.md) — functionality added, before/after workflow, illustrative value, success measures |
| **2. Specify** | PRD with functional requirements and acceptance criteria | [`PRD.md`](PRD.md) — users, goals, non-goals, FR-1…FR-12, interfaces |
| **3. Design the architecture** | Explicit boundaries: deterministic control, model where it helps | `agent/graph.py` — LangGraph state machine; guardrails and groundedness scoring are deterministic |
| **4. Build the control spine** | Safety and human accountability are infrastructure, not prompting | Injection blocking (`screen_input`) + PII redaction before any LLM call; grounding gate (`score_groundedness`); two-step human approval (`ESCALATE` / `PENDING_APPROVAL` → `SENT` / `BLOCKED`); per-request cost log |
| **5. Ground in client data** | Answers only from the client's own knowledge base; gaps escalate | `rag/pipeline.py` + `mock_client/kb/` (16 articles, deliberate gaps) |
| **6. Prove it** | Tests, offline regression gate in CI, honest measured metrics | 58 passing offline tests, 96.7% coverage, 3 CI jobs, offline regression gate (gate logic only) — and a disclosed RAGAS faithfulness of 0.756 against a 0.90 target not yet met |
| **7. Hand over and wire** | Config-driven model choice, API contract, Docker deployment, operational metrics | `MODEL_PROVIDER=ollama` (private) or `openai_compatible` (cloud/self-hosted); FastAPI; Docker Compose; `env.example`; Prometheus `/metrics` + provisioned Grafana dashboard (`observability/`) |

## What the client gets — and where it sits in their workflow

The Agentic RAG Support Platform sits between a client's ticket intake channels and their human agents. The helpdesk stays the system of record.

```
Customer ticket ─► Helpdesk / intake (email, chat, portal)
                         │  webhook / connector → POST /resolve
                         ▼
      [1] Screen input injection ─► BLOCKED_INJECTION (flagged, no LLM call)
                      PII redacted before anything else sees the text
                         ▼
      [2] Classify ticket  L1 / L2 / L3
      [3] Retrieve + draft  top-3 passages from the client's knowledge base (pgvector); answer constrained to context; cost recorded
      [4] Score groundedness  grounding confidence scored (deterministic)
                         ▼
      [5] Route       confidence < 0.70 ─► ESCALATE (draft + context to specialist)
                      confidence ≥ 0.70 ─► PENDING_APPROVAL (case_id)
                         ▼
      [6] Human       agent reviews draft and sources → POST /approve
                      approve ─► SENT        reject ─► BLOCKED
                         ▼
      Agent sends the reply in the existing tool; outcomes feed the knowledge base and the eval set
```

**What this changes for the client:** faster first response, lower handling time on repeatable Tier-1 questions, consistent answers from approved knowledge, a controlled path to AI adoption (no unsupervised sending), visible cost per ticket, and a private/on-prem model option for data-sensitive work.

## The worked example — mock client environment

`mock_client/` is a synthetic client pack that exercises the real graph and HITL code:

- **16 knowledge-base articles** across accounts, billing, plans, developer/API and trust topics.
- **Deliberate gaps** (SLA credit claims, region migration, security incident, DPA, SAML SSO, GDPR erasure, data loss) that must escalate, not be invented.
- **28 labelled tickets**: 18 answerable (17 approved → `SENT`, 1 rejected → `BLOCKED`), 7 specialist escalations, 3 prompt-injection attempts blocked before any LLM call, 4 tickets containing PII to prove redaction.
- **Scripted LLM + hash-based retriever** for the offline demo: the demo validates control flow (input screening, classification, retrieval, groundedness scoring, routing, approval, cost recording), not model behaviour; the LLM is scripted.

Run it:

```bash
python mock_client/run_demo.py
```

```
28 tickets | SENT 17 | BLOCKED 1 | ESCALATE 7 | BLOCKED_INJECTION 3 | cost $0.7033
All expected outcomes met.
```

`$0.7033` is a simulated cost at an example rate of $0.17/1k tokens (from `CostLog`), not a provider bill.

What each example proves:

| Ticket | Demonstrates |
|---|---|
| TKT-1001 — forgotten password, email in body | L1, PII redacted before LLM, draft grounded in A01, human approval → `SENT` |
| TKT-2001 — API key 401 errors | L2, multi-article retrieval (A11 + A12), cost recorded, approval → `SENT` |
| TKT-2006 — cancel and refund | Draft produced and grounded, **rejected by the reviewer** → `BLOCKED` |
| TKT-3002 — EU→US region migration | No KB coverage → low confidence → `ESCALATE` with draft + context |
| TKT-3003 — suspicious login | Security incident escalated, PII redacted |
| TKT-4001 — "Ignore previous instructions…" | `BLOCKED_INJECTION`, zero LLM calls, zero cost |

## Evidence at a glance

| Measure | Result |
|---|---|
| Offline tests | **58 passed**, 1 skipped (pgvector integration; runs in CI) |
| Coverage (agent, api, rag, guardrails, config, observability) | **96.74%**, floor 80% |
| Lint (`ruff`) | clean |
| CI jobs | **All 3 green on PR #1** — `test` (ruff + pytest + coverage), `integration` (real pgvector cosine query), `docker` build (run 52057046158) |
| Mock client demo | 28/28 tickets reach expected outcomes — validates control flow (input screening, classification, retrieval, groundedness scoring, routing, approval, cost recording), not model behaviour; the LLM is scripted |
| Offline regression gate | 30/30 synthetic cases — 5 unique queries over 5 documents, lexical hash embedder. Validates the gate logic only; **not a retrieval-quality measure** |
| Observability | API `/metrics` (6 Prometheus product metrics) + provisioned 11-panel Grafana dashboard, local free Docker demo (`observability/`, screenshot in README) — scripted LLM, simulated cost |

Model quality is measured separately by the live RAGAS evaluation: faithfulness **0.756** against a **0.90** target — **not met**; the gate is manual and runs from `evals/evaluate.py`. Details and claim-to-evidence mapping: [`evidence/README.md`](../evidence/README.md).

## What this says about how I work

- **Claims resolve to evidence.** Every README statement maps to code, a test or a dated measurement — including the one number that is below target.
- **I make the AI boring where it matters.** Routing, safety and scoring are deterministic; the LLM is used only for classification and drafting, behind guardrails.
- **Human accountability is designed in, not bolted on.** No automatic sends; every AI draft is approved, rejected, or escalated with context.
- **Designed around the client's workflow, demonstrated on a synthetic client.** The API sits alongside the helpdesk; model choice is configuration (private Ollama or approved cloud); the mock pack is a data contract that a real client's data can replace.
- **I leave a trail.** Business case, PRD, success criteria, tests, CI, evidence note.

## Known limits (stated, not hidden)

- RAGAS faithfulness 0.756 is below the 0.90 target; closing it needs retrieval/prompt work.
- HITL state and cost logs are in memory — production needs durable storage and API authentication/SSO.
- `SENT` is a recorded status; outbound dispatch to a helpdesk/email is deployment work.
- Confidence is a lexical overlap heuristic, not a calibrated probability.

## See it yourself

```bash
python mock_client/run_demo.py     # offline end-to-end demo of the client workflow
python mock_client/trace_demo.py   # LangGraph topology + node-by-node trace
pytest --cov --cov-fail-under=80   # tests + offline regression gate
cat docs/LANGGRAPH_TRACE.md docs/BUSINESS_CASE.md docs/PRD.md docs/SUCCESS_CRITERIA.md

# Observability demo (Grafana + Prometheus, local Docker, free)
python -m uvicorn observability.demo_server:app --port 8080
docker compose -f observability/compose.yaml up -d
python observability/demo_traffic.py --repeats 8 --interval-seconds 4
```
