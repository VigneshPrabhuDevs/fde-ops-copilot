from mcp_servers import runbook_server


def test_propose_deduplicates_and_requires_approval(tmp_path, monkeypatch):
    monkeypatch.setattr(runbook_server, "APPROVAL_STORE_PATH", tmp_path / "approvals.json")

    first = runbook_server.propose_runbook_escalation(
        action_type="hold_invoice",
        target_id="INV-1001",
        severity="high",
        reason="Amount mismatch on invoice",
    )
    assert first["blocked"] is False
    assert first["status"] == "pending_approval"
    assert first["requires_human_approval"] is True

    second = runbook_server.propose_runbook_escalation(
        action_type="hold_invoice",
        target_id="INV-1001",
        severity="high",
        reason="Amount mismatch on invoice",
    )
    assert second["deduplicated"] is True
    assert second["approval_id"] == first["approval_id"]

    executed = runbook_server.execute_approved_runbook(first["approval_id"], approver="finance_lead")
    assert executed["status"] == "executed"

    replay = runbook_server.execute_approved_runbook(first["approval_id"], approver="finance_lead")
    assert replay["status"] == "already_executed"
