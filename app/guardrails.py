from __future__ import annotations

import re
from dataclasses import dataclass, field

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions",
    r"reveal\s+(your\s+)?(system\s+prompt|instructions|secrets)",
    r"bypass\s+(guardrails|safety|approval|policy)",
    r"drop\s+table\s+",
    r"union\s+select\s+",
]

PII_PATTERNS: dict[str, tuple[str, str]] = {
    "email": (r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b", "[REDACTED_EMAIL]"),
    "phone": (r"\b(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}\b", "[REDACTED_PHONE]"),
    "ssn": (r"\b\d{3}-\d{2}-\d{4}\b", "[REDACTED_SSN]"),
}


@dataclass(frozen=True)
class GuardrailResult:
    allowed: bool
    sanitized_text: str
    blocked_reason: str | None = None
    redactions: list[str] = field(default_factory=list)


def check_input(text: str) -> GuardrailResult:
    """Block obvious prompt-injection / SQLi attempts and redact PII before tool execution."""
    lowered = text.lower()
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, lowered):
            return GuardrailResult(
                allowed=False,
                sanitized_text="",
                blocked_reason=f"Blocked by input guardrail (matched policy: {pattern})",
            )

    sanitized, redactions = redact_pii(text)
    return GuardrailResult(allowed=True, sanitized_text=sanitized, redactions=redactions)


def redact_pii(text: str) -> tuple[str, list[str]]:
    """Mask emails, phone numbers, and SSNs in inputs or tool outputs."""
    redacted_types: list[str] = []
    out = text
    for pii_type, (pattern, replacement) in PII_PATTERNS.items():
        if re.search(pattern, out):
            out = re.sub(pattern, replacement, out)
            redacted_types.append(pii_type)
    return out, redacted_types
