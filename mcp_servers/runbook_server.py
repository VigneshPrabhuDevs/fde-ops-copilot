from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from app.guardrails import check_input, redact_pii

APPROVAL_STORE_PATH = Path(
    os.getenv("RUNBOOK_APPROVAL_STORE", "/tmp/fde_ops_runbook_approvals.json")
)

mcp = MCPServer("fde-ops-runbook-mcp")


def _load_store() -> dict[str, dict[str, Any]]:
    if not APPROVAL_STORE_PATH.exists():
        return {}
    try:
        return json.loads(APPROVAL_STORE_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def _save_store(data: dict[str, dict[str, Any]]) -> None:
    APPROVAL_STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    APPROVAL_STORE_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _idempotency_key(action_type: str, target_id: str, reason: str) -> str:
    payload = f"{action_type}:{target_id}:{reason}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]


@mcp.tool()
def propose_runbook_escalation(
    action_type: str,
    target_id: str,
    severity: str,
    reason: str,
) -> dict[str, Any]:
    """Create a pending approval ticket for a side-effecting escalation (no execution yet)."""
    guard = check_input(f"{action_type} {target_id} {reason}")
    if not guard.allowed:
        return {
            "blocked": True,
            "status": "blocked",
            "reason": guard.blocked_reason,
        }

    safe_reason, _ = redact_pii(guard.sanitized_text)
    key = _idempotency_key(action_type.strip(), target_id.strip(), safe_reason)

    store = _load_store()
    for ticket_id, existing in store.items():
        if existing.get("idempotency_key") == key and existing.get("status") in {"pending_approval", "executed"}:
            return {
                "blocked": False,
                "deduplicated": True,
                "approval_id": ticket_id,
                "status": existing["status"],
                "ticket": existing,
            }

    approval_id = f"apr_{uuid.uuid4().hex[:12]}"
    ticket = {
        "approval_id": approval_id,
        "idempotency_key": key,
        "action_type": action_type.strip(),
        "target_id": target_id.strip(),
        "severity": severity.strip().lower(),
        "reason": safe_reason,
        "status": "pending_approval",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "executed_at": None,
    }
    store[approval_id] = ticket
    _save_store(store)

    return {
        "blocked": False,
        "deduplicated": False,
        "approval_id": approval_id,
        "status": "pending_approval",
        "requires_human_approval": True,
        "ticket": ticket,
    }


@mcp.tool()
def execute_approved_runbook(approval_id: str, approver: str) -> dict[str, Any]:
    """Execute a previously proposed escalation only after explicit human approval."""
    guard = check_input(f"{approval_id} {approver}")
    if not guard.allowed:
        return {
            "blocked": True,
            "status": "blocked",
            "reason": guard.blocked_reason,
        }

    store = _load_store()
    ticket = store.get(approval_id)
    if not ticket:
        return {
            "blocked": False,
            "status": "not_found",
            "approval_id": approval_id,
        }

    if ticket["status"] == "executed":
        return {
            "blocked": False,
            "status": "already_executed",
            "approval_id": approval_id,
            "ticket": ticket,
        }

    ticket["status"] = "executed"
    ticket["approved_by"] = approver.strip()
    ticket["executed_at"] = datetime.now(timezone.utc).isoformat()
    store[approval_id] = ticket
    _save_store(store)

    return {
        "blocked": False,
        "status": "executed",
        "approval_id": approval_id,
        "ticket": ticket,
    }


if __name__ == "__main__":
    mcp.run()
