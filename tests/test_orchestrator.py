from app import agent_orchestrator


def test_orchestrator_proposes_escalation_on_conflict(tmp_path, monkeypatch):
    monkeypatch.setattr(
        agent_orchestrator.ops_rag_server,
        "search_ops_docs",
        lambda q, top_k=3: {"abstained": False, "blocked": False, "answer": "SLA 99.95%", "citations": []},
    )
    monkeypatch.setattr(
        agent_orchestrator.ledger_server,
        "check_ledger_conflict",
        lambda **kwargs: {
            "blocked": False,
            "has_conflict": True,
            "conflicts": [{"type": "amount_mismatch", "existing": "1250.50", "proposed": "999.00"}],
        },
    )
    monkeypatch.setattr(
        agent_orchestrator.runbook_server,
        "APPROVAL_STORE_PATH",
        tmp_path / "approvals.json",
    )

    res = agent_orchestrator.run_ops_triage(
        question="Verify vendor SLA and invoice INV-1001",
        external_id="INV-1001",
        proposed_amount="999.00",
        proposed_currency="USD",
        max_steps=4,
    )
    assert res.blocked is False
    assert res.steps_used == 3
    assert res.escalation_ticket is not None
    assert res.escalation_ticket["status"] == "pending_approval"
    assert res.trace == [
        "mcp1.search_ops_docs",
        "mcp2.check_ledger_conflict",
        "mcp3.propose_runbook_escalation",
    ]
