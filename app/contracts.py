from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


CURRENCY_SYMBOLS = {
    "$": "USD",
    "€": "EUR",
    "£": "GBP",
    "₹": "INR",
}

DATE_FORMATS = (
    "%Y-%m-%d",
    "%m/%d/%Y",
    "%d-%m-%Y",
    "%Y/%m/%d",
    "%b %d, %Y",
)


class NormalizedRecord(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    external_id: str = Field(min_length=1)
    vendor_name: str = Field(min_length=1)
    amount: Decimal = Field(gt=Decimal("0"))
    currency: str = Field(default="USD", min_length=3, max_length=10)
    record_date: date

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value: Any) -> str:
        if value is None or str(value).strip() == "":
            return "USD"
        code = str(value).strip().upper()
        if code in CURRENCY_SYMBOLS:
            return CURRENCY_SYMBOLS[code]
        if not re.fullmatch(r"[A-Z]{3}", code):
            raise ValueError(f"Invalid currency code: {value!r}")
        return code

    @field_validator("amount", mode="before")
    @classmethod
    def normalize_amount(cls, value: Any) -> Decimal:
        if value is None:
            raise ValueError("Missing amount")
        raw = str(value).strip()
        if not raw:
            raise ValueError("Empty amount")
        # Strip common currency prefixes/suffixes and commas
        cleaned = re.sub(r"^(USD|EUR|GBP|INR|\$|€|£|₹)\s*", "", raw, flags=re.IGNORECASE)
        cleaned = cleaned.replace(",", "").strip()
        try:
            parsed = Decimal(cleaned)
        except InvalidOperation as exc:
            raise ValueError(f"Unparseable amount: {value!r}") from exc
        if parsed.is_nan() or parsed.is_infinite():
            raise ValueError(f"Non-finite amount: {value!r}")
        if parsed <= Decimal("0"):
            raise ValueError(f"Amount must be > 0, got {parsed}")
        return parsed.quantize(Decimal("0.01"))

    @field_validator("record_date", mode="before")
    @classmethod
    def normalize_date(cls, value: Any) -> date:
        if isinstance(value, date) and not isinstance(value, datetime):
            return value
        if value is None:
            raise ValueError("Missing record_date")
        raw = str(value).strip()
        for fmt in DATE_FORMATS:
            try:
                return datetime.strptime(raw, fmt).date()
            except ValueError:
                continue
        raise ValueError(f"Unparseable date: {value!r}")


class QuarantinedRow(BaseModel):
    row_number: int
    raw_payload: dict[str, Any]
    error_reason: str


class BatchValidationResult(BaseModel):
    valid_records: list[NormalizedRecord]
    quarantined_rows: list[QuarantinedRow]
    duplicates_in_batch: int = 0


def validate_rows(
    rows: list[dict[str, Any]],
    *,
    dedupe_within_batch: bool = True,
) -> BatchValidationResult:
    valid_records: list[NormalizedRecord] = []
    quarantined_rows: list[QuarantinedRow] = []
    seen_ids: set[str] = set()
    duplicates_in_batch = 0

    for idx, row in enumerate(rows, start=1):
        normalized_input = {
            "external_id": row.get("external_id") or row.get("id") or "",
            "vendor_name": row.get("vendor_name") or row.get("vendor") or "",
            "amount": row.get("amount"),
            "currency": row.get("currency") or row.get("amount"),
            "record_date": row.get("record_date") or row.get("date") or "",
        }
        # Preserve explicit currency column if present and non-empty
        if row.get("currency") not in (None, ""):
            normalized_input["currency"] = row.get("currency")
        else:
            raw_amt = str(row.get("amount") or "").strip()
            detected = next((sym for sym in CURRENCY_SYMBOLS if raw_amt.startswith(sym)), None)
            normalized_input["currency"] = detected or "USD"

        try:
            record = NormalizedRecord.model_validate(normalized_input)
        except Exception as exc:
            quarantined_rows.append(
                QuarantinedRow(
                    row_number=idx,
                    raw_payload=dict(row),
                    error_reason=str(exc),
                )
            )
            continue

        if dedupe_within_batch and record.external_id in seen_ids:
            duplicates_in_batch += 1
            quarantined_rows.append(
                QuarantinedRow(
                    row_number=idx,
                    raw_payload=dict(row),
                    error_reason=f"Duplicate external_id in batch: {record.external_id}",
                )
            )
            continue

        seen_ids.add(record.external_id)
        valid_records.append(record)

    return BatchValidationResult(
        valid_records=valid_records,
        quarantined_rows=quarantined_rows,
        duplicates_in_batch=duplicates_in_batch,
    )


def parse_csv_bytes(content: bytes) -> list[dict[str, Any]]:
    text = content.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    return [dict(row) for row in reader]
