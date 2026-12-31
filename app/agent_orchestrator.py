from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.guardrails import check_input
from mcp_servers import ledger_server, ops_rag_server, runbook_server


@dataclass
class OrchestratorResult:
    blocked: bool
    steps_used: int
    max_steps: int
    ops_summary: dict[str, Any] = field(default_factory=dict)
    ledger_check: dict[str, Any] | None = None
    escalation_ticket: dict[str, Any] | None = None
    trace: list[str] = field(default_factory=list)


def run_ops_triage(
    question: str,
    external_id: str | None = None,
    proposed_amount: str | None = None,
    proposed_currency: str | None = None,
    max_steps: int = 4,
) -> OrchestratorResult:
    """Bounded multi-MCP triage workflow: Guardrails -> MCP 1 -> MCP 2 -> MCP 3 (propose only)."""
    trace: list[str] = []
    steps = 0

    guard = check_input(question)
    if not guard.allowed:
        return OrchestratorResult(
            blocked=True,
            steps_used=steps,
            max_steps=max_steps,
            trace=["blocked_by_input_guardrail"],
        )

    steps += 1
    trace.append("mcp1.search_ops_docs")
    ops_out = ops_rag_server.search_ops_docs(guard.sanitized_text, top_k=3)

    ledger_out: dict[str, Any] | None = None
    if external_id and steps < max_steps:
        steps += 1
        trace.append("mcp2.check_ledger_conflict")
        ledger_out = ledger_server.check_ledger_conflict(
            external_id=external_id,
            expected_amount=proposed_amount,
            expected_currency=proposed_currency,
        )

    escalation_out: dict[str, Any] | None = None
    needs_escalation = bool(ledger_out and ledger_out.get("has_conflict")) or bool(
        ops_out.get("abstained") and external_id
    )
    if needs_escalation and external_id and steps < max_steps:
        steps += 1
        trace.append("mcp3.propose_runbook_escalation")
        conflicts = (ledger_out or {}).get("conflicts", [])
        reason = (
            f"Ledger conflict detected for {external_id}: {conflicts}"
            if conflicts
            else f"Unresolved ops query ({guard.sanitized_text}) for {external_id}"
        )
        escalation_out = runbook_server.propose_runbook_escalation(
            action_type="hold_invoice_and_page_oncall",
            target_id=external_id,
            severity="high" if conflicts else "medium",
            reason=reason,
        )

    return OrchestratorResult(
        blocked=False,
        steps_used=steps,
        max_steps=max_steps,
        ops_summary=ops_out,
        ledger_check=ledger_out,
        escalation_ticket=escalation_out,
        trace=trace,
    )
