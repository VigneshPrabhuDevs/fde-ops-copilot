from app import vertex_client


def test_embed_text_deterministic_fallback(monkeypatch):
    monkeypatch.delenv("VERTEX_ENABLED", raising=False)
    r1 = vertex_client.embed_text("vendor SLA", dim=128)
    r2 = vertex_client.embed_text("vendor SLA", dim=128)
    assert r1.provider == "local_fallback"
    assert r1.dimension == 128
    assert r1.vector == r2.vector


def test_synthesize_abstains_on_empty_excerpts(monkeypatch):
    monkeypatch.delenv("VERTEX_ENABLED", raising=False)
    out = vertex_client.synthesize_grounded_answer("Any SLA?", [])
    assert out["abstained"] is True
    assert out["answer"] == ""
