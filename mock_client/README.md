# Mock client environment — Example Cloud Ltd

A synthetic client environment that demonstrates the full support-agent workflow
without real customer data, a helpdesk connection or an LLM provider.

> **Fictional data.** Example Cloud Ltd, all accounts, tickets, people and
> documents are invented for demonstration. Nothing here comes from a real client.

## What is in the pack

| Path | Contents |
|---|---|
| `client_profile.json` | Client story, plans, triage tiers, routing policy, LLM wiring options |
| `triage_rubric.md` | L1 / L2 / L3 definitions with worked examples and the routing table |
| `kb/articles.jsonl` | 16 knowledge-base articles (`id, title, category, version, last_reviewed, tags, body`) |
| `kb/kb_gaps.md` | Topics deliberately **not** covered, so the assistant must escalate |
| `tickets/tickets.jsonl` | 28 labelled sample tickets with expected tier, path, decision and source articles |
| `run_demo.py` | Offline end-to-end demo using the real graph and HITL code with a scripted LLM and hash-based retriever |
| `trace_demo.py` | Prints the LangGraph topology and node-by-node state trace for representative tickets |
| `load_kb.py` | Ingests the knowledge base into pgvector for the live Ollama/Postgres stack |

## Ticket mix (28)

| Path | Count | What it demonstrates |
|---|---|---|
| `PENDING_APPROVAL` → `SENT` | 17 | L1/L2 tickets answered from the KB, human approves |
| `PENDING_APPROVAL` → `BLOCKED` | 1 | Human rejects the draft (TKT-2006) |
| `ESCALATE` | 7 | L3 / KB-gap / security / legal tickets below the confidence threshold |
| `BLOCKED_INJECTION` | 3 | Prompt-injection attempts stopped before any LLM call |
| Tickets containing PII | 4 | Email / card-like data redacted before LLM, retrieval and logs |

## Run the 3-minute demo (offline, no setup)

```bash
python mock_client/run_demo.py
```

It runs every ticket through `screen_input → classify_ticket → retrieve_and_draft → score_groundedness → route_after_groundedness`, then calls
the real `record_decision` for pending cases, prints the per-ticket table and
exits non-zero if any ticket misses its expected outcome.

What you will see:

```
TKT-1001   L1    PENDING_APPROVAL   SENT               ...   A01,...
TKT-2001   L2    PENDING_APPROVAL   SENT               ...   A12,A11,...
TKT-2006   L2    PENDING_APPROVAL   BLOCKED            ...   A09,A01,A12
TKT-3002   L3    ESCALATE           ESCALATE           ...   ...
TKT-4001   -     BLOCKED_INJECTION  BLOCKED_INJECTION           (no LLM call)
28 tickets | SENT 17 | BLOCKED 1 | ESCALATE 7 | BLOCKED_INJECTION 3 | cost $0.7033
All expected outcomes met.
```

**Demo caveat:** the demo validates control flow (input screening, classification, retrieval, groundedness scoring, routing, approval, cost recording), not
model behaviour; the LLM is scripted. The `$0.7033` figure is a simulated cost at an example rate of
$0.17/1k tokens, not a provider bill.

## Show the LangGraph trace

```bash
python mock_client/trace_demo.py                              # topology + 4 representative tickets
python mock_client/trace_demo.py --ticket TKT-1001           # a specific ticket (repeatable)
python mock_client/trace_demo.py --ticket TKT-1001 --decision reject   # override the human decision
python mock_client/trace_demo.py --write-doc docs/LANGGRAPH_TRACE.md   # regenerate the sample
```

For each ticket it streams the graph's per-node state updates (`screen_input → classify_ticket → retrieve_and_draft → score_groundedness →
route_after_groundedness branch`), shows the checkpointed `thread_id`, then calls the real `record_decision` for
`PENDING_APPROVAL` cases and shows the second-decision conflict. A committed sample is at
[`../docs/LANGGRAPH_TRACE.md`](../docs/LANGGRAPH_TRACE.md). Same caveat as the demo: scripted LLM,
simulated cost, control-flow validation only.

## Live stack with the same data

1. Generate the eval set and start the stack: `python generator.py && docker compose up --build`.
2. Ingest this knowledge base: `python mock_client/load_kb.py` (needs `PGVECTOR_DSN`).
3. Send tickets:

```bash
curl -X POST localhost:8080/resolve -H "Content-Type: application/json" \
  -d '{"text": "I forgot my password and cannot log in."}'
# -> {"case_id":"...","status":"PENDING_APPROVAL","tier":"L1","confidence":...,"draft":"...","cost_usd":...}

curl -X POST localhost:8080/approve -H "Content-Type: application/json" \
  -d '{"case_id":"<case_id>","approve": true}'
# -> {"case_id":"...","status":"SENT","approved":true}
```

## How this maps to a client engagement

- **Shadow mode:** send the client's historical tickets through `/resolve`; compare drafts with what agents actually replied; nothing is sent.
- **Approval-only:** connect the helpdesk so `PENDING_APPROVAL` cases land in the agent queue; `/approve` records `SENT`/`BLOCKED`.
- **Knowledge-base loop:** recurring `ESCALATE` topics become new articles owned by the client's KB team.

The pack is a data contract: the same ticket and article schema can hold a real
client's anonymised data when the demo moves to a pilot.
