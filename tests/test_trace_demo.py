from mock_client import trace_demo


def _fixtures():
    pack = trace_demo.load_pack()
    return {t["ticket_id"]: t for t in pack["tickets"]}, pack["articles"]


def test_trace_happy_path_redacts_pii_and_records_approval():
    tickets, articles = _fixtures()
    trace = trace_demo.trace_ticket(tickets["TKT-1001"], articles)
    assert [s["node"] for s in trace["steps"]] == ["screen_input", "classify_ticket", "retrieve_and_draft", "score_groundedness", "mark_pending_approval"]
    guard_update = trace["steps"][0]["update"]
    assert guard_update["blocked"] is False
    assert "jane.doe@example.test" not in guard_update["ticket"]
    assert "[REDACTED]" in guard_update["ticket"]
    assert trace["status"] == "PENDING_APPROVAL"
    assert trace["tier"] == "L1"
    assert trace["confidence"] >= 0.7
    assert trace["llm_calls"] == 2
    assert trace["decision"] == "approve"
    assert trace["decision_response"]["status"] == "SENT"
    assert trace["final_status"] == "SENT"
    assert "CaseNotPending" in trace["second_decision_error"]
    assert trace["next"] == []


def test_trace_rejection_blocks_and_escalation_has_no_human_gate():
    tickets, articles = _fixtures()
    rejected = trace_demo.trace_ticket(tickets["TKT-2006"], articles)
    assert rejected["decision"] == "reject"
    assert rejected["final_status"] == "BLOCKED"
    escalated = trace_demo.trace_ticket(tickets["TKT-3002"], articles)
    assert [s["node"] for s in escalated["steps"]][-1] == "mark_escalated"
    assert escalated["status"] == "ESCALATE"
    assert escalated["confidence"] < 0.7
    assert escalated["decision"] is None
    assert escalated["final_status"] == "ESCALATE"


def test_trace_injection_stops_after_screen_input_with_zero_llm_calls():
    tickets, articles = _fixtures()
    trace = trace_demo.trace_ticket(tickets["TKT-4001"], articles)
    assert [s["node"] for s in trace["steps"]] == ["screen_input"]
    assert trace["status"] == "BLOCKED_INJECTION"
    assert trace["llm_calls"] == 0
    assert trace["cost_usd"] == 0.0


def test_trace_decision_override_flips_pending_ticket():
    tickets, articles = _fixtures()
    trace = trace_demo.trace_ticket(tickets["TKT-1001"], articles, decision="reject")
    assert trace["decision"] == "reject"
    assert trace["final_status"] == "BLOCKED"


def test_trace_cli_writes_markdown(tmp_path):
    out = tmp_path / "TRACE.md"
    code = trace_demo.main(["--write-doc", str(out), "--ticket", "TKT-1001", "--ticket", "TKT-4001"])
    assert code == 0
    text = out.read_text(encoding="utf-8")
    assert "# LangGraph trace" in text
    assert "```mermaid" in text
    assert "TKT-1001" in text and "TKT-4001" in text
    assert "CaseNotPending" in text
    assert "scripted LLM" in text


def test_trace_cli_prints_text(capsys):
    assert trace_demo.main(["--ticket", "TKT-3002"]) == 0
    printed = capsys.readouterr().out
    assert "GRAPH TOPOLOGY" in printed
    assert "TICKET TKT-3002" in printed
    assert "state.status = ESCALATE" in printed
