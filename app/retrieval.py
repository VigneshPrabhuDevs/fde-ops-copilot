from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: int
    source_filename: str
    page_number: int
    chunk_index: int
    content: str
    vector_rank: int | None
    keyword_rank: int | None
    vector_score: float | None
    keyword_score: float | None
    rrf_score: float


def fuse_rrf(
    vector_hits: list[dict],
    keyword_hits: list[dict],
    top_k: int = 5,
    rrf_k: int = 60,
) -> list[RetrievedChunk]:
    """Combine pgvector cosine results and PostgreSQL FTS results using RRF."""
    merged: dict[int, dict] = {}

    for rank, row in enumerate(vector_hits, start=1):
        cid = int(row["id"])
        entry = merged.setdefault(
            cid,
            {
                "chunk_id": cid,
                "source_filename": row["source_filename"],
                "page_number": int(row["page_number"]),
                "chunk_index": int(row["chunk_index"]),
                "content": row["content"],
                "vector_rank": None,
                "keyword_rank": None,
                "vector_score": None,
                "keyword_score": None,
                "rrf_score": 0.0,
            },
        )
        entry["vector_rank"] = rank
        entry["vector_score"] = float(row["vector_score"])
        entry["rrf_score"] += 1.0 / (rrf_k + rank)

    for rank, row in enumerate(keyword_hits, start=1):
        cid = int(row["id"])
        entry = merged.setdefault(
            cid,
            {
                "chunk_id": cid,
                "source_filename": row["source_filename"],
                "page_number": int(row["page_number"]),
                "chunk_index": int(row["chunk_index"]),
                "content": row["content"],
                "vector_rank": None,
                "keyword_rank": None,
                "vector_score": None,
                "keyword_score": None,
                "rrf_score": 0.0,
            },
        )
        entry["keyword_rank"] = rank
        entry["keyword_score"] = float(row["keyword_score"])
        entry["rrf_score"] += 1.0 / (rrf_k + rank)

    ranked = sorted(merged.values(), key=lambda item: item["rrf_score"], reverse=True)[:top_k]
    return [RetrievedChunk(**item) for item in ranked]


def build_extractive_answer(question: str, chunks: list[RetrievedChunk]) -> str:
    """Deterministic grounded summary until an LLM synthesizer is plugged in."""
    if not chunks:
        return f'No indexed document chunks matched "{question}".'

    lines = [f'Top grounded excerpts for "{question}":']
    for idx, chunk in enumerate(chunks, start=1):
        snippet = " ".join(chunk.content.split())
        if len(snippet) > 220:
            snippet = snippet[:217].rstrip() + "..."
        lines.append(
            f"[{idx}] ({chunk.source_filename}, p.{chunk.page_number}, chunk {chunk.chunk_index}) {snippet}"
        )
    return "\n".join(lines)
