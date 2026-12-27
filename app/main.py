from __future__ import annotations
import os

import io
import uuid

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from pypdf import PdfReader

from app.chunker import chunk_pages
from app.contracts import parse_csv_bytes, validate_rows
from app.db import (
    check_health,
    get_quarantine_report,
    insert_quarantined_rows,
    upsert_document_chunks,
    upsert_valid_records,
)
from app.embeddings import embed_texts

app = FastAPI(title="FDE Ops Copilot API", version="0.4.0")


@app.get("/health")
def health():
    return check_health()


@app.post("/ingest")
async def ingest_file(file: UploadFile = File(...)):
    filename = file.filename or "unknown"
    lower_name = filename.lower()
    raw_bytes = await file.read()
    batch_id = f"batch_{uuid.uuid4().hex[:8]}"

    if lower_name.endswith(".csv"):
        rows = parse_csv_bytes(raw_bytes)
        validation = validate_rows(rows)
        accepted, db_duplicates = upsert_valid_records(
            batch_id=batch_id,
            records=validation.valid_records,
        )
        quarantined_count = insert_quarantined_rows(
            batch_id=batch_id,
            rows=validation.quarantined_rows,
        )
        return {
            "batch_id": batch_id,
            "filename": filename,
            "file_type": "csv",
            "total_seen": len(rows),
            "accepted": accepted,
            "quarantined": quarantined_count,
            "duplicates_skipped": db_duplicates,
        }

    if lower_name.endswith(".pdf"):
        try:
            reader = PdfReader(io.BytesIO(raw_bytes))
            pages = [page.extract_text() or "" for page in reader.pages]
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid PDF: {exc}") from exc

        chunks = chunk_pages(source_filename=filename, pages=pages)
        embeddings = embed_texts([c.content for c in chunks]) if chunks else []
        chunks_created, chunks_skipped = upsert_document_chunks(
            batch_id=batch_id,
            chunks=chunks,
            embeddings=embeddings,
        )

        return {
            "batch_id": batch_id,
            "filename": filename,
            "file_type": "pdf",
            "page_count": len(pages),
            "total_chars_extracted": sum(len(p) for p in pages),
            "chunks_total": len(chunks),
            "chunks_created": chunks_created,
            "chunks_skipped": chunks_skipped,
            "status": "indexed_in_pgvector",
        }

    raise HTTPException(
        status_code=400,
        detail="Unsupported file type. Upload a .csv or .pdf file.",
    )


@app.get("/quarantine")
def quarantine(
    batch_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
):
    return get_quarantine_report(batch_id=batch_id, limit=limit)


from pydantic import BaseModel, Field
from app.retrieval import build_abstention_answer, build_extractive_answer, filter_relevant_chunks


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)


class Citation(BaseModel):
    chunk_id: int
    source_filename: str
    page_number: int
    chunk_index: int
    vector_rank: int | None
    keyword_rank: int | None
    vector_score: float | None
    keyword_score: float | None
    rrf_score: float
    excerpt: str


class QueryResponse(BaseModel):
    question: str
    answer: str
    abstained: bool = False
    citations: list[Citation]


@app.post("/query", response_model=QueryResponse)
def query_docs(payload: QueryRequest):
    from app.db import hybrid_search_chunks

    query_vec = embed_texts([payload.question])[0]
    raw_hits = hybrid_search_chunks(
        query_text=payload.question,
        query_embedding=query_vec,
        top_k=payload.top_k,
    )
    min_vec = float(os.getenv("MIN_VECTOR_SCORE", "0.08"))
    hits = filter_relevant_chunks(raw_hits, min_vector_score=min_vec, question=payload.question)
    citations = [
        Citation(
            chunk_id=h.chunk_id,
            source_filename=h.source_filename,
            page_number=h.page_number,
            chunk_index=h.chunk_index,
            vector_rank=h.vector_rank,
            keyword_rank=h.keyword_rank,
            vector_score=h.vector_score,
            keyword_score=h.keyword_score,
            rrf_score=round(h.rrf_score, 6),
            excerpt=h.content,
        )
        for h in hits
    ]
    if not hits:
        return QueryResponse(
            question=payload.question,
            answer=build_abstention_answer(payload.question),
            abstained=True,
            citations=[],
        )

    return QueryResponse(
        question=payload.question,
        answer=build_extractive_answer(payload.question, hits),
        abstained=False,
        citations=citations,
    )
