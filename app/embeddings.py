from __future__ import annotations

import hashlib
import math
import os
import re

EMBEDDING_DIM = int(os.getenv("EMBEDDING_DIM", "768"))


def embed_texts(texts: list[str], dim: int = EMBEDDING_DIM) -> list[list[float]]:
    """Deterministic unit-normalized fallback embeddings for offline/local smoke tests.

    Swap this body for Vertex AI / Gemini embeddings once API credentials are wired
    in your environment, keeping output length == dim.
    """
    vectors: list[list[float]] = []
    for text in texts:
        buckets = [0.0] * dim
        tokens = re.findall(r"[a-z0-9_]+", text.lower()) or ["<empty>"]
        for token in tokens:
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=16).digest()
            idx = int.from_bytes(digest[:4], "little") % dim
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            buckets[idx] += sign

        norm = math.sqrt(sum(v * v for v in buckets)) or 1.0
        vectors.append([v / norm for v in buckets])
    return vectors
