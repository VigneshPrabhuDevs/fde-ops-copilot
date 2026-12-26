from evals.run_eval import compute_recall_at_k, compute_reciprocal_rank


def test_recall_and_rr_scoring():
    retrieved = [("a.pdf", 2), ("a.pdf", 1), ("a.pdf", 3)]
    expected = {("a.pdf", 1), ("a.pdf", 3)}

    assert compute_recall_at_k(retrieved, expected, k=3) == 1.0
    assert compute_recall_at_k(retrieved, expected, k=1) == 0.0
    assert compute_reciprocal_rank(retrieved, expected) == 0.5
