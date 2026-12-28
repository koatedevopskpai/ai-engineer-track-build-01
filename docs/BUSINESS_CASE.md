# Business Case — Agentic RAG Support Platform

*Client-facing business case. Demonstrated on the synthetic client Example Cloud Ltd (see `mock_client/`).*

## 1. Executive summary

The Agentic RAG Support Platform is an AI support assistant that turns a client's own knowledge base into accurate, source-grounded **draft replies**, triages every incoming ticket by complexity, escalates anything it is not confident about, and requires a **named human to approve every reply** before it is sent.

It does not replace the client's helpdesk. It sits alongside it: ticket in → screen_input, classify_ticket, retrieve_and_draft, score_groundedness, route → human review → reply out. The client gets faster first responses, shorter handling time and more consistent answers without handing customers to an unsupervised chatbot.

## 2. The client problem

| Pain | Effect on the support operation |
|---|---|
| Repetitive Tier-1 questions consume agent time | Experienced agents spend hours on password resets, billing dates, refund rules and cancellations |
| Knowledge is scattered across articles, SOPs and wikis | Agents search several places; new starters take weeks to become productive; answers vary by agent |
| Generic AI chatbots hallucinate and cannot cite sources | Unusable for regulated or brand-sensitive customer contact; create compliance and reputational risk |
| No confidence signal on AI output | Teams either avoid AI or review everything manually with no triage |
| No visibility of AI cost or quality | Support leaders cannot justify expansion or prove the tool is safe |

## 3. What the product is

An API-first, agentic Retrieval-Augmented Generation (RAG) assistant for customer support:

- **Knowledge grounding** — the client's knowledge base is indexed into a private vector store (PostgreSQL + pgvector); answers are drafted only from retrieved passages.
- **Agent workflow (LangGraph)** — `screen_input → classify_ticket → retrieve_and_draft → score_groundedness → route_after_groundedness`, with state checkpointed per case.
- **Human-in-the-loop by design** — AI drafts; a person approves, edits or blocks.
- **Safety guardrails before the model** — prompt-injection blocking and PII redaction; per-request cost is logged.
- **Portable models** — runs against a local/private LLM (Ollama) or an approved OpenAI-compatible provider via configuration, so data-residency needs can be met.
- **Packaged for deployment** — FastAPI service, Docker Compose with pgvector, environment-based configuration.

## 4. What functionality it adds to the client

| Capability | What it does | Client value |
|---|---|---|
| **Ticket triage** | Classifies each ticket L1 / L2 / L3 | Routes work to the right queue and skill level |
| **Grounded retrieval** | Pulls the most relevant knowledge-base passages for the ticket (pgvector cosine search) | Answers come from the client's own approved content |
| **Context-locked drafting** | Drafts a reply instructed to use only the retrieved context; says it cannot answer when context is insufficient | Reduces hallucinated or off-policy answers |
| **Grounding check and auto-escalation** | Scores how well the draft is grounded; below 0.70 it goes to a specialist with context and draft attached | Uncertain cases never reach the customer unsupervised |
| **Two-step human approval** | High-confidence drafts are queued as `PENDING_APPROVAL` with a case ID; an agent approves (`SENT`) or rejects (`BLOCKED`) | Human accountability for every outbound AI reply |
| **Prompt-injection blocking** | Detects manipulation phrases in the ticket and blocks them before any model call | Protects the assistant from hostile input |
| **PII redaction** | Removes emails and card-like numbers before text reaches the model, retrieval or logs | Reduces data-protection exposure |
| **Cost tracking** | Records tokens and cost per request and returns totals | Cost per ticket becomes a managed KPI |
| **Quality gates** | Offline regression gate in CI (gate logic only; not a retrieval-quality measure); live RAGAS evaluation for faithfulness and answer relevance | Evidence that changes do not degrade accuracy |
| **Integration API** | `POST /resolve`, `POST /approve`, `GET /health` | Drops into existing tooling without replacing the helpdesk |
| **Model portability** | Provider and model selected by environment variable | Supports private on-prem or approved cloud models |

**Not yet in the reference build — deployment work for a client:** durable approval storage, outbound message dispatch (the build records a status; a connector sends), authentication/SSO, helpdesk/email connectors, a reviewer console, and ingestion of the client's full knowledge base at scale.

## 5. How it fits into the client's workflow

The webhook/connector integration layer sits between the helpdesk and the platform. The helpdesk remains the system of record.

| Step | Who | Platform action | What the helpdesk / agent sees |
|---|---|---|---|
| 1 | Customer / helpdesk | Ticket arrives | Ticket in normal queue |
| 2 | Integration | Helpdesk sends ticket text to `POST /resolve` | — |
| 3 | Platform | Injection check and PII redaction | Flag if blocked (`BLOCKED_INJECTION`) |
| 4 | Platform | Tier classification | L1/L2/L3 tag |
| 5 | Platform | Knowledge retrieval, grounded draft, confidence score, cost log | Draft, source context, confidence, cost |
| 6 | Platform | Routing decision | `ESCALATE` to specialist, or `PENDING_APPROVAL` in the agent review queue |
| 7 | Support agent | Approve or reject via `POST /approve` | `SENT` or `BLOCKED` recorded against the case |
| 8 | Support agent | Send reply in the existing tool | Reply to customer; approvals, edits and escalations feed the knowledge base and evaluation |

**Before vs after**

| Today | With the platform |
|---|---|
| Agent reads, searches several documents, writes reply | Draft ready in seconds, grounded in the client's knowledge base |
| Triage levels assigned manually | Suggested automatically on arrival |
| New agents take weeks to learn answers | New agents review drafts with the attached sources |
| "Can we use AI?" blocked by risk concerns | Confidence gate + human approval + injection/PII guardrails make adoption controlled |
| Quality checked after complaints | Continuous deterministic gate and approval/escalation metrics |

## 6. Value and illustrative return

Figures are **illustrative** and would be replaced with the client's baselines during discovery.

| Assumption | Example value | Used in |
|---|---|---|
| Tickets per month | 4,000 | all lines |
| Share eligible for a Tier-1 knowledge-base answer | 35% → 1,400 tickets/month | 4,000 × 35% |
| Average handle time today | 8 minutes | all lines |
| Share of eligible tickets handled with an approved draft | 70% → 980 tickets/month | 1,400 × 70% |
| Draft-first handle-time saving on tickets **not** handled with an approved draft | 20% | remaining tickets |
| Productive hours per FTE per month | 160 | FTE equivalent |

| Line | Formula | Result |
|---|---|---|
| Time recovered on tickets handled with an approved draft | 980 tickets × 8 min = 7,840 min ÷ 60 | **130.7 hours/month** |
| Remaining tickets (not handled with an approved draft) | 4,000 − 980 | 3,020 tickets/month |
| Draft-first saving on remaining tickets | 3,020 tickets × 8 min × 20% = 4,832 min ÷ 60 | **80.5 hours/month** |
| **Indicative capacity returned** | 130.7 + 80.5 = 211.2 hours/month ÷ 160 hours per FTE | **≈ 211 hours/month (≈ 1.32 FTE)** |

Qualitative gains: consistent answers across agents and shifts, faster first response, faster onboarding, controlled risk through human sign-off, audit-ready decisions, visible cost per ticket, and a private/on-prem model option for data-sensitive clients.

## 7. Success measures

| Measure | Current reference build | Target |
|---|---|---|
| Answer faithfulness (RAGAS) | **0.756** measured on the 30-case synthetic golden set | ≥ 0.90 before expanding scope |
| Offline regression gate | 30/30 synthetic cases (5 unique queries over 5 documents, lexical hash embedder) — gate logic only; not a retrieval-quality measure | Pass on every change |
| AI replies sent without human approval | 0 (by design) | 0 always |
| Injection attempts reaching the LLM | 0 (3/3 blocked in the mock client) | 0 always |
| PII reaching the LLM / retrieval / logs | 0 in tests | 0 always |
| Demonstrations meeting expected outcome | 28/28 mock-client tickets | Maintained as scenarios grow |
| Escalation rate, drafts approved without edits, time to first response, handle time, cost per ticket | To be baselined during a client pilot | Agreed per client |

## 8. Adoption path

| Phase | What happens | Exit criterion |
|---|---|---|
| **0. Discovery** (1–2 weeks) | Choose one queue, collect the knowledge base and historical tickets, agree KPIs, build a client golden set | Signed-off success measures |
| **1. Shadow mode** (2–3 weeks) | Ingest the knowledge base; platform drafts in parallel with agents; nothing is sent; compare drafts with actual replies | Retrieval and grounding targets met |
| **2. Approval-only** (2–4 weeks) | Connect the outbound channel, add reviewer workflow, SSO and audit; agents approve/reject live | Pilot queue live with zero unapproved sends |
| **3. Expand** | More queues, languages, knowledge-base feedback loop, threshold tuning | Agreed volume and quality targets across queues |

Commercial shape: open-source core (no licence fee), hosting and LLM costs (local Ollama = infrastructure only; cloud model usage is logged per ticket), plus onboarding services for knowledge-base ingestion, helpdesk integration and the pilot.

## 9. Risks and controls

| Risk | Control |
|---|---|
| Hallucinated or off-policy answer | Context-only prompt, groundedness confidence, auto-escalation, human approval, evaluation gate |
| Prompt injection via ticket text | Blocked before the model is called; flagged to a human |
| Personal data sent to a model | Redaction before model/retrieval/logs; private local LLM option |
| Runaway AI cost | Per-request cost logging; budgets agreed per queue; local model option |
| Weak answers where the knowledge base has gaps | Low confidence escalates; escalations become knowledge-base improvement tickets |
| Over-trust in early rollout | Shadow mode first; approval-only rollout; no autonomous sending |
| Production gaps (auth, dispatch, durable audit) | Explicitly scoped as pilot-phase implementation items before live use |

## 10. Decision requested

Approve a **shadow-mode pilot on one support queue**, with the success measures in §7 agreed up front and a go/no-go review at the end of Phase 1 before any AI reply is sent to a customer.
