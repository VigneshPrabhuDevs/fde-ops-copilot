from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class EmbeddingResult:
    provider: str
    model: str
    dimension: int
    vector: list[float]


def _deterministic_hash_embedding(text: str, dim: int = 256) -> list[float]:
    """Deterministic local fallback embedding for offline tests/dev."""
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    vals: list[float] = []
    while len(vals) < dim:
        for b in digest:
            vals.append((b / 127.5) - 1.0)
            if len(vals) == dim:
                break
        digest = hashlib.sha256(digest).digest()
    return vals


def embed_text(text: str, dim: int = 256) -> EmbeddingResult:
    """Embed text using Vertex AI when VERTEX_ENABLED=true, else deterministic fallback."""
    enabled = os.getenv("VERTEX_ENABLED", "false").lower() in {"1", "true", "yes"}
    project = os.getenv("GOOGLE_CLOUD_PROJECT")
    location = os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1")
    model_name = os.getenv("VERTEX_EMBED_MODEL", "text-embedding-005")

    if enabled and project:
        try:
            from google import genai  # type: ignore

            client = genai.Client(vertexai=True, project=project, location=location)
            resp = client.models.embed_content(model=model_name, contents=text)
            vec = list(resp.embeddings[0].values)
            return EmbeddingResult(
                provider="vertex_ai",
                model=model_name,
                dimension=len(vec),
                vector=vec,
            )
        except Exception:
            pass

    vec = _deterministic_hash_embedding(text, dim=dim)
    return EmbeddingResult(
        provider="local_fallback",
        model="sha256-v1",
        dimension=len(vec),
        vector=vec,
    )


def synthesize_grounded_answer(
    question: str,
    excerpts: list[str],
    model_name: str | None = None,
) -> dict[str, Any]:
    """Optional grounded synthesis via Gemini on Vertex AI; falls back to extractive summary."""
    enabled = os.getenv("VERTEX_ENABLED", "false").lower() in {"1", "true", "yes"}
    project = os.getenv("GOOGLE_CLOUD_PROJECT")
    location = os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1")
    model = model_name or os.getenv("VERTEX_GEN_MODEL", "gemini-2.5-flash")

    if not excerpts:
        return {
            "provider": "abstention_gate",
            "model": "none",
            "answer": "",
            "abstained": True,
        }

    if enabled and project:
        try:
            from google import genai  # type: ignore

            client = genai.Client(vertexai=True, project=project, location=location)
            prompt = (
                "Answer ONLY using the provided excerpts. If insufficient, reply ABSTAIN.\n\n"
                f"Question: {question}\n\nExcerpts:\n" + "\n---\n".join(excerpts)
            )
            resp = client.models.generate_content(model=model, contents=prompt)
            text = (resp.text or "").strip()
            if not text or text.upper().startswith("ABSTAIN"):
                return {
                    "provider": "vertex_ai",
                    "model": model,
                    "answer": "",
                    "abstained": True,
                }
            return {
                "provider": "vertex_ai",
                "model": model,
                "answer": text,
                "abstained": False,
            }
        except Exception:
            pass

    return {
        "provider": "extractive_fallback",
        "model": "extractive-v1",
        "answer": f'Top grounded excerpts for "{question}":\n' + "\n".join(excerpts[:3]),
        "abstained": False,
    }
