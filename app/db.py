from __future__ import annotations

import json
import os
from typing import Any

import psycopg
from psycopg.rows import dict_row

from app.chunker import DocumentChunk
from app.retrieval import RetrievedChunk, fuse_rrf
from app.contracts import NormalizedRecord, QuarantinedRow

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://fde_user:fde_pass@db:5432/fde_ops",
)


def get_connection() -> psycopg.Connection:
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def check_health() -> dict[str, Any]:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database() AS db_name;")
            db_name = cur.fetchone()["db_name"]
            cur.execute(
                """
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public'
                  AND table_name IN ('ingested_records', 'quarantined_records')
                ORDER BY table_name;
                """
            )
            tables = [row["table_name"] for row in cur.fetchall()]
    return {
        "status": "ok",
        "db_connected": True,
        "database": db_name,
        "tables_ready": tables,
    }


def upsert_valid_records(
    batch_id: str,
    records: list[NormalizedRecord],
) -> tuple[int, int]:
    """Insert valid records idempotently. Returns (accepted, duplicates_skipped)."""
    accepted = 0
    duplicates_skipped = 0

    with get_connection() as conn:
        with conn.cursor() as cur:
            for rec in records:
                raw_payload = json.dumps(rec.model_dump(mode="json"))
                cur.execute(
                    """
                    INSERT INTO ingested_records (
                        external_id, vendor_name, amount, currency, record_date, raw_payload, batch_id
                    )
                    VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s)
                    ON CONFLICT (external_id) DO NOTHING
                    RETURNING external_id;
                    """,
                    (
                        rec.external_id,
                        rec.vendor_name,
                        rec.amount,
                        rec.currency,
                        rec.record_date,
                        raw_payload,
                        batch_id,
                    ),
                )
                if cur.fetchone() is not None:
                    accepted += 1
                else:
                    duplicates_skipped += 1
        conn.commit()

    return accepted, duplicates_skipped


def insert_quarantined_rows(
    batch_id: str,
    rows: list[QuarantinedRow],
) -> int:
    if not rows:
        return 0

    with get_connection() as conn:
        with conn.cursor() as cur:
            for row in rows:
                cur.execute(
                    """
                    INSERT INTO quarantined_records (raw_payload, error_reason, batch_id)
                    VALUES (%s::jsonb, %s, %s);
                    """,
                    (json.dumps(row.raw_payload), row.error_reason, batch_id),
                )
        conn.commit()

    return len(rows)


def get_quarantine_report(
    batch_id: str | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    with get_connection() as conn:
        with conn.cursor() as cur:
            if batch_id:
                cur.execute(
                    """
                    SELECT id, batch_id, raw_payload, error_reason, created_at
                    FROM quarantined_records
                    WHERE batch_id = %s
                    ORDER BY created_at DESC
                    LIMIT %s;
                    """,
                    (batch_id, limit),
                )
            else:
                cur.execute(
                    """
                    SELECT id, batch_id, raw_payload, error_reason, created_at
                    FROM quarantined_records
                    ORDER BY created_at DESC
                    LIMIT %s;
                    """,
                    (limit,),
                )
            records = cur.fetchall()
            for r in records:
                if r.get("created_at") is not None:
                    r["created_at"] = r["created_at"].isoformat()

            cur.execute("SELECT COUNT(*) AS total FROM quarantined_records;")
            total_quarantined = cur.fetchone()["total"]

    return {
        "total_quarantined": total_quarantined,
        "returned": len(records),
        "filter_batch_id": batch_id,
        "records": records,
    }


def _to_vector_literal(embedding: list[float]) -> str:
    return "[" + ",".join(f"{v:.8f}" for v in embedding) + "]"


def upsert_document_chunks(
    batch_id: str,
    chunks: list[DocumentChunk],
    embeddings: list[list[float]],
) -> tuple[int, int]:
    """Insert document chunks + embeddings idempotently. Returns (chunks_created, chunks_skipped)."""
    if len(chunks) != len(embeddings):
        raise ValueError("chunks and embeddings must have the same length")

    chunks_created = 0
    chunks_skipped = 0

    with get_connection() as conn:
        with conn.cursor() as cur:
            for chunk, emb in zip(chunks, embeddings):
                vector_literal = _to_vector_literal(emb)
                cur.execute(
                    """
                    INSERT INTO document_chunks (
                        batch_id,
                        source_filename,
                        page_number,
                        chunk_index,
                        chunk_hash,
                        content,
                        embedding
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s::vector)
                    ON CONFLICT (chunk_hash) DO NOTHING
                    RETURNING id;
                    """,
                    (
                        batch_id,
                        chunk.source_filename,
                        chunk.page_number,
                        chunk.chunk_index,
                        chunk.chunk_hash,
                        chunk.content,
                        vector_literal,
                    ),
                )
                if cur.fetchone() is not None:
                    chunks_created += 1
                else:
                    chunks_skipped += 1
        conn.commit()

    return chunks_created, chunks_skipped


def hybrid_search_chunks(
    query_text: str,
    query_embedding: list[float],
    top_k: int = 5,
    candidate_k: int = 20,
) -> list[RetrievedChunk]:
    """Run vector cosine + FTS keyword retrieval and merge via Reciprocal Rank Fusion."""
    vector_literal = _to_vector_literal(query_embedding)

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    id,
                    source_filename,
                    page_number,
                    chunk_index,
                    content,
                    1 - (embedding <=> %s::vector) AS vector_score
                FROM document_chunks
                WHERE embedding IS NOT NULL
                ORDER BY embedding <=> %s::vector
                LIMIT %s;
                """,
                (vector_literal, vector_literal, candidate_k),
            )
            vec_cols = [desc[0] for desc in (cur.description or [])]
            vector_hits = [
                row if isinstance(row, dict) else dict(zip(vec_cols, row))
                for row in cur.fetchall()
            ]

            cur.execute(
                """
                SELECT
                    id,
                    source_filename,
                    page_number,
                    chunk_index,
                    content,
                    ts_rank_cd(content_tsv, plainto_tsquery('english', %s)) AS keyword_score
                FROM document_chunks
                WHERE content_tsv @@ plainto_tsquery('english', %s)
                ORDER BY keyword_score DESC
                LIMIT %s;
                """,
                (query_text, query_text, candidate_k),
            )
            kw_cols = [desc[0] for desc in (cur.description or [])]
            keyword_hits = [
                row if isinstance(row, dict) else dict(zip(kw_cols, row))
                for row in cur.fetchall()
            ]

    return fuse_rrf(vector_hits=vector_hits, keyword_hits=keyword_hits, top_k=top_k)
