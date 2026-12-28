from __future__ import annotations

import os
from typing import Any

import httpx
from mcp.server.mcpserver import MCPServer

from app.guardrails import check_input, redact_pii

API_BASE_URL = os.getenv("FDE_API_BASE_URL", "http://localhost:8000")

mcp = MCPServer("fde-ops-rag-mcp")


def _post_query(question: str, top_k: int = 3) -> dict[str, Any]:
    with httpx.Client(timeout=15.0) as client:
        resp = client.post(
            f"{API_BASE_URL}/query",
            json={"question": question, "top_k": top_k},
        )
        resp.raise_for_status()
        return resp.json()


def _get_quarantine(batch_id: str | None = None) -> dict[str, Any]:
    params = {"batch_id": batch_id} if batch_id else {}
    with httpx.Client(timeout=15.0) as client:
        resp = client.get(f"{API_BASE_URL}/quarantine", params=params)
        resp.raise_for_status()
        return resp.json()


@mcp.tool()
def search_ops_docs(question: str, top_k: int = 3) -> dict[str, Any]:
    """Read-only hybrid RAG search over indexed operational documents with citations and abstention."""
    guard = check_input(question)
    if not guard.allowed:
        return {
            "abstained": True,
            "blocked": True,
            "reason": guard.blocked_reason,
            "answer": "",
            "citations": [],
        }

    result = _post_query(guard.sanitized_text, top_k=top_k)
    safe_answer, out_redactions = redact_pii(str(result.get("answer", "")))
    return {
        "abstained": bool(result.get("abstained", False)),
        "blocked": False,
        "answer": safe_answer,
        "citations": result.get("citations", []),
        "redactions": sorted(set(guard.redactions + out_redactions)),
    }


@mcp.tool()
def get_quarantine_summary(batch_id: str | None = None) -> dict[str, Any]:
    """Read-only lookup of quarantined ingestion rows and validation errors."""
    data = _get_quarantine(batch_id=batch_id)
    return {
        "batch_id": batch_id,
        "quarantine": data,
    }


if __name__ == "__main__":
    mcp.run()
