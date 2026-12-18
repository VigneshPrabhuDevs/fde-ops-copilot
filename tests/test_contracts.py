from datetime import date
from decimal import Decimal
from pathlib import Path

from pypdf import PdfReader

from app.contracts import parse_csv_bytes, validate_rows


def test_dirty_csv_splits_valid_and_quarantined():
    fixture_path = Path("fixtures/dirty_invoices.csv")
    rows = parse_csv_bytes(fixture_path.read_bytes())

    result = validate_rows(rows)

    assert [r.external_id for r in result.valid_records] == [
        "INV-1001",
        "INV-1002",
        "INV-1003",
    ]
    assert result.valid_records[0].amount == Decimal("1250.50")
    assert result.valid_records[0].record_date == date(2026, 12, 1)
    assert result.valid_records[1].currency == "EUR"
    assert result.valid_records[1].record_date == date(2026, 12, 2)

    assert result.duplicates_in_batch == 1
    assert len(result.quarantined_rows) == 6
    quarantined_reasons = " | ".join(q.error_reason for q in result.quarantined_rows)
    assert "Duplicate external_id in batch: INV-1001" in quarantined_reasons
    assert "Amount must be > 0" in quarantined_reasons
    assert "Unparseable date" in quarantined_reasons


def test_sample_pdf_has_three_readable_pages():
    pdf_path = Path("fixtures/sample_ops_report.pdf")
    reader = PdfReader(str(pdf_path))
    assert len(reader.pages) == 3
    assert "Vendor SLA Summary" in reader.pages[0].extract_text()
    assert "Quarantine Policy" in reader.pages[1].extract_text()
    assert "Escalation Runbook" in reader.pages[2].extract_text()
