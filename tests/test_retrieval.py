from app.retrieval import fuse_rrf


def test_fuse_rrf_prioritizes_overlap_and_preserves_citations():
    vec_hits = [
        {"id": 1, "source_filename": "a.pdf", "page_number": 1, "chunk_index": 0, "content": "alpha", "vector_score": 0.9},
        {"id": 2, "source_filename": "a.pdf", "page_number": 2, "chunk_index": 0, "content": "beta", "vector_score": 0.8},
    ]
    kw_hits = [
        {"id": 2, "source_filename": "a.pdf", "page_number": 2, "chunk_index": 0, "content": "beta", "keyword_score": 0.7},
        {"id": 3, "source_filename": "b.pdf", "page_number": 1, "chunk_index": 1, "content": "gamma", "keyword_score": 0.4},
    ]

    fused = fuse_rrf(vec_hits, kw_hits, top_k=3)
    assert [c.chunk_id for c in fused] == [2, 1, 3]
    assert fused[0].vector_rank == 2
    assert fused[0].keyword_rank == 1
    assert fused[0].page_number == 2


def test_filter_relevant_chunks_drops_low_signal_rows():
    from app.retrieval import RetrievedChunk, filter_relevant_chunks

    chunks = [
        RetrievedChunk(1, "a.pdf", 1, 0, "exact hit", None, 1, 0.05, 0.2, 0.016),
        RetrievedChunk(2, "a.pdf", 2, 0, "semantic hit", 1, None, 0.35, None, 0.016),
        RetrievedChunk(3, "a.pdf", 3, 0, "noise", 2, None, 0.05, None, 0.015),
    ]
    kept = filter_relevant_chunks(chunks, min_vector_score=0.20)
    assert [c.chunk_id for c in kept] == [1, 2]
