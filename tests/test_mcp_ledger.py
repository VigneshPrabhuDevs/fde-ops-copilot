from datetime import date, datetime, timezone
from decimal import Decimal

from mcp_servers import ledger_server


def test_lookup_ledger_record_blocks_sqli():
    out = ledger_server.lookup_ledger_record("INV-1 UNION SELECT * FROM ingested_records")
    assert out["blocked"] is True
    assert out["records"] == []


def test_check_ledger_conflict_detects_amount_and_currency_mismatch(monkeypatch):
    monkeypatch.setattr(
        ledger_server,
        "_fetch_records_by_external_id",
        lambda ext_id: [
            {
                "id": 1,
                "external_id": ext_id,
                "vendor_name": "Acme Cloud",
                "amount": Decimal("1250.50"),
                "currency": "USD",
                "record_date": date(2026, 12, 1),
                "batch_id": "batch_test",
                "created_at": datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc),
            }
        ],
    )
    out = ledger_server.check_ledger_conflict(
        external_id="INV-1001",
        expected_amount="1500.00",
        expected_currency="EUR",
    )
    assert out["blocked"] is False
    assert out["has_conflict"] is True
    types = {c["type"] for c in out["conflicts"]}
    assert types == {"amount_mismatch", "currency_mismatch"}


def test_summarize_vendor_ledger_aggregates_totals(monkeypatch):
    monkeypatch.setattr(
        ledger_server,
        "_fetch_vendor_records",
        lambda vendor, limit=25: [
            {
                "id": 1,
                "external_id": "INV-1001",
                "vendor_name": "Acme Cloud",
                "amount": Decimal("1250.50"),
                "currency": "USD",
                "record_date": date(2026, 12, 1),
                "batch_id": "b1",
                "created_at": datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc),
            },
            {
                "id": 2,
                "external_id": "INV-1002",
                "vendor_name": "Acme Cloud",
                "amount": Decimal("249.50"),
                "currency": "USD",
                "record_date": date(2026, 12, 5),
                "batch_id": "b1",
                "created_at": datetime(2026, 12, 20, 12, 5, tzinfo=timezone.utc),
            },
        ],
    )
    out = ledger_server.summarize_vendor_ledger("Acme Cloud")
    assert out["blocked"] is False
    assert out["count"] == 2
    assert out["totals_by_currency"] == {"USD": "1500.00"}
