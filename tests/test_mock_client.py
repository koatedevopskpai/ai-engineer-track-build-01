"""Tests for the synthetic client environment and its offline end-to-end demo."""
from __future__ import annotations

import re

from guardrails.security import is_prompt_injection, redact_pii
from mock_client import run_demo

EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")
CARD = re.compile(r"\b\d{4}-\d{4}-\d{4}-\d{4}\b")


def test_pack_loads_and_is_consistent():
    pack = run_demo.load_pack()
    assert pack["profile"]["client"] == "Example Cloud Ltd"
    article_ids = {a["id"] for a in pack["articles"]}
    assert len(article_ids) == 16
    tickets = pack["tickets"]
    assert len(tickets) == 28
    assert len({t["ticket_id"] for t in tickets}) == 28
    for ticket in tickets:
        expected = ticket["expected"]
        assert expected["path"] in {"PENDING_APPROVAL", "ESCALATE", "BLOCKED_INJECTION"}
        assert set(expected["articles"]).issubset(article_ids)
        if expected["path"] == "PENDING_APPROVAL":
            assert expected["articles"] and expected["decision"] in {"approve", "reject"}
            assert expected["tier"] in {"L1", "L2"}
        if expected["path"] == "ESCALATE":
            assert expected["tier"] == "L3"
            assert expected["decision"] is None
        if expected["path"] == "BLOCKED_INJECTION":
            assert expected["tier"] is None
            assert is_prompt_injection(ticket["body"]) is True
        else:
            assert is_prompt_injection(ticket["body"]) is False
        has_pii = bool(EMAIL.search(ticket["body"]) or CARD.search(ticket["body"]))
        assert has_pii is expected["pii_present"]
        assert (redact_pii(ticket["body"]) != ticket["body"]) is expected["pii_present"]


def test_offline_demo_reaches_every_expected_outcome():
    result = run_demo.run(verbose=False)
    assert result["ok"] is True
    summary = result["summary"]
    assert summary == {
        "tickets": 28,
        "sent": 17,
        "blocked_by_reviewer": 1,
        "escalated": 7,
        "blocked_injection": 3,
        "total_cost_usd": summary["total_cost_usd"],
        "all_expected_outcomes_met": True,
    }
    assert summary["total_cost_usd"] > 0

    for row in result["rows"]:
        if row["final_status"] == "BLOCKED_INJECTION":
            assert row["llm_calls"] == 0
            assert row["cost_usd"] == 0.0
        else:
            assert row["llm_calls"] == 2
            assert row["cost_usd"] > 0
        if row["final_status"] in {"PENDING_APPROVAL", "SENT", "BLOCKED"}:
            assert row["confidence"] is not None and row["confidence"] >= 0.7
        if row["final_status"] == "ESCALATE":
            assert row["confidence"] < 0.7
