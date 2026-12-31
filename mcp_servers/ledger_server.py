from __future__ import annotations

import os
from datetime import date
from decimal import Decimal
from typing import Any

import psycopg
from mcp.server.mcpserver import MCPServer
from psycopg.rows import dict_row

from app.guardrails import check_input, redact_pii

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://fde_user:fde_pass@localhost:5432/fde_ops",
)

mcp = MCPServer("fde-ops-ledger-mcp")


def _get_connection() -> psycopg.Connection[Any]:
    return psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=5)


def _fetch_records_by_external_id(external_id: str) -> list[dict[str, Any]]:
    sql = """
        SELECT id, external_id, vendor_name, amount, currency, record_date, batch_id, created_at
        FROM ingested_records
        WHERE external_id = %s
        ORDER BY created_at DESC;
    """
    with _get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (external_id,))
            return [dict(r) for r in cur.fetchall()]


def _fetch_vendor_records(vendor_name: str, limit: int = 25) -> list[dict[str, Any]]:
    safe_limit = max(1, min(limit, 100))
    sql = """
        SELECT id, external_id, vendor_name, amount, currency, record_date, batch_id, created_at
        FROM ingested_records
        WHERE vendor_name ILIKE %s
        ORDER BY record_date DESC, id DESC
        LIMIT %s;
    """
    with _get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (f"%{vendor_name}%", safe_limit))
            return [dict(r) for r in cur.fetchall()]


def _serialize_row(row: dict[str, Any]) -> dict[str, Any]:
    vendor, _ = redact_pii(str(row.get("vendor_name", "")))
    amount = row.get("amount")
    record_date = row.get("record_date")
    created_at = row.get("created_at")
    return {
        "id": row.get("id"),
        "external_id": row.get("external_id"),
        "vendor_name": vendor,
        "amount": str(amount) if isinstance(amount, Decimal) else amount,
        "currency": row.get("currency"),
        "record_date": record_date.isoformat() if isinstance(record_date, date) else record_date,
        "batch_id": row.get("batch_id"),
        "created_at": created_at.isoformat() if hasattr(created_at, "isoformat") else created_at,
    }


@mcp.tool()
def lookup_ledger_record(external_id: str) -> dict[str, Any]:
    """Read-only lookup of ingested ledger records by external_id."""
    guard = check_input(external_id)
    if not guard.allowed:
        return {
            "blocked": True,
            "reason": guard.blocked_reason,
            "records": [],
        }

    rows = _fetch_records_by_external_id(guard.sanitized_text.strip())
    return {
        "blocked": False,
        "external_id": guard.sanitized_text.strip(),
        "count": len(rows),
        "records": [_serialize_row(r) for r in rows],
        "redactions": guard.redactions,
    }


@mcp.tool()
def check_ledger_conflict(
    external_id: str,
    expected_amount: str | None = None,
    expected_currency: str | None = None,
    expected_vendor: str | None = None,
) -> dict[str, Any]:
    """Deterministic conflict check comparing a proposed invoice/record against ingested_records."""
    guard = check_input(f"{external_id} {expected_vendor or ''}")
    if not guard.allowed:
        return {
            "blocked": True,
            "has_conflict": True,
            "reason": guard.blocked_reason,
            "conflicts": [],
        }

    rows = _fetch_records_by_external_id(external_id.strip())
    if not rows:
        return {
            "blocked": False,
            "status": "not_found",
            "has_conflict": False,
            "conflicts": [],
            "existing_count": 0,
        }

    conflicts: list[dict[str, Any]] = []
    if len(rows) > 1:
        conflicts.append(
            {
                "type": "duplicate_external_id",
                "detail": f"Found {len(rows)} rows for external_id={external_id}",
            }
        )

    latest = rows[0]
    if expected_currency and str(latest.get("currency", "")).upper() != expected_currency.upper():
        conflicts.append(
            {
                "type": "currency_mismatch",
                "existing": latest.get("currency"),
                "proposed": expected_currency.upper(),
            }
        )

    if expected_amount is not None:
        existing_amt = Decimal(str(latest.get("amount")))
        proposed_amt = Decimal(str(expected_amount))
        if existing_amt != proposed_amt:
            conflicts.append(
                {
                    "type": "amount_mismatch",
                    "existing": str(existing_amt),
                    "proposed": str(proposed_amt),
                }
            )

    if expected_vendor:
        existing_vendor = str(latest.get("vendor_name", "")).strip().lower()
        proposed_vendor = expected_vendor.strip().lower()
        if existing_vendor != proposed_vendor:
            conflicts.append(
                {
                    "type": "vendor_mismatch",
                    "existing": latest.get("vendor_name"),
                    "proposed": expected_vendor,
                }
            )

    return {
        "blocked": False,
        "status": "conflict_detected" if conflicts else "consistent",
        "has_conflict": bool(conflicts),
        "conflicts": conflicts,
        "record": _serialize_row(latest),
    }


@mcp.tool()
def summarize_vendor_ledger(vendor_name: str, limit: int = 25) -> dict[str, Any]:
    """Read-only summary of ingested records and total spend by currency for a vendor."""
    guard = check_input(vendor_name)
    if not guard.allowed:
        return {
            "blocked": True,
            "reason": guard.blocked_reason,
            "totals_by_currency": {},
            "records": [],
        }

    rows = _fetch_vendor_records(guard.sanitized_text.strip(), limit=limit)
    totals: dict[str, Decimal] = {}
    for row in rows:
        curr = str(row.get("currency") or "UNKNOWN")
        amt = Decimal(str(row.get("amount") or "0"))
        totals[curr] = totals.get(curr, Decimal("0")) + amt

    return {
        "blocked": False,
        "vendor_query": guard.sanitized_text.strip(),
        "count": len(rows),
        "totals_by_currency": {k: str(v) for k, v in totals.items()},
        "records": [_serialize_row(r) for r in rows],
    }


if __name__ == "__main__":
    mcp.run()
