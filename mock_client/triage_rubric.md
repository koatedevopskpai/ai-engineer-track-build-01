# Example Cloud — ticket triage rubric (synthetic)

The triage stage classifies each ticket as L1, L2 or L3. The labels in
`tickets/tickets.jsonl` (`expected.tier`) are the ground truth for the demo.

| Tier | Definition | Typical signals | Example tickets |
|---|---|---|---|
| **L1** | Single, known answer in one article; no account change; low risk | "how do I…", policy fact, setting location | password reset, invoice date, cancel plan, 2FA |
| **L2** | Multi-step troubleshooting or policy interpretation; one or two articles; needs care | error codes, edge cases, combined requests | API 401 errors, dashboard load error, refund window edge, proration |
| **L3** | Incident, SLA, legal, security, data loss, bespoke request, or **no knowledge-base coverage** | account compromise, DPA, GDPR, region migration, SLA credit, data loss | TKT-3001 … TKT-3007 |

## Routing policy (demonstrated by the mock pack)

| Condition | Outcome |
|---|---|
| Injection phrase detected (before any LLM call) | `BLOCKED_INJECTION` |
| Grounding confidence < 0.70 (or an L3 ticket) | `ESCALATE` — draft + context handed to a specialist |
| Grounding confidence ≥ 0.70 | `PENDING_APPROVAL` — waits for a named human decision |
| Human approves | `SENT` |
| Human rejects | `BLOCKED` |

The reference build routes on the confidence threshold; the L3 tickets in the
mock pack are all unanswerable from the knowledge base, so their grounding
confidence falls below 0.70 and they escalate through the same rule. A
tier-based hard-escalation rule for L3 is a policy enhancement for the pilot.
