from __future__ import annotations

import hashlib
from dataclasses import dataclass


@dataclass(frozen=True)
class DocumentChunk:
    source_filename: str
    page_number: int
    chunk_index: int
    chunk_hash: str
    content: str


def chunk_pages(
    source_filename: str,
    pages: list[str],
    chunk_size: int = 600,
    overlap: int = 100,
) -> list[DocumentChunk]:
    if overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size")

    chunks: list[DocumentChunk] = []
    step = chunk_size - overlap

    for page_idx, raw_text in enumerate(pages, start=1):
        normalized = " ".join(raw_text.split())
        if not normalized:
            continue

        start = 0
        local_idx = 0
        while start < len(normalized):
            piece = normalized[start : start + chunk_size].strip()
            if piece:
                digest_input = f"{source_filename}:{page_idx}:{piece}".encode("utf-8")
                chunk_hash = hashlib.sha256(digest_input).hexdigest()
                chunks.append(
                    DocumentChunk(
                        source_filename=source_filename,
                        page_number=page_idx,
                        chunk_index=local_idx,
                        chunk_hash=chunk_hash,
                        content=piece,
                    )
                )
                local_idx += 1
            start += step

    return chunks
