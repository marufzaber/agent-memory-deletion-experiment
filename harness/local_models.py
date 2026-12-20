"""Local CPU models (Anthropic has no embedding API): one shared embedder and one shared cross-encoder per process.

Revisions are pinned; the Docker image downloads exactly these and runs offline.
"""
from __future__ import annotations

import threading
from typing import Any

EMBED_MODEL = "BAAI/bge-small-en-v1.5"
EMBED_REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
EMBED_DIM = 384
RERANK_MODEL = "BAAI/bge-reranker-v2-m3"
RERANK_REVISION = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"

_lock = threading.Lock()
_embedder: Any = None
_cross: Any = None


def embedder():
    global _embedder
    with _lock:
        if _embedder is None:
            from sentence_transformers import SentenceTransformer
            _embedder = SentenceTransformer(EMBED_MODEL, revision=EMBED_REVISION, device="cpu")
        return _embedder


def cross_encoder():
    global _cross
    with _lock:
        if _cross is None:
            from sentence_transformers import CrossEncoder
            _cross = CrossEncoder(RERANK_MODEL, revision=RERANK_REVISION, device="cpu")
        return _cross


def embed(texts: list[str]) -> list[list[float]]:
    return embedder().encode(texts, convert_to_numpy=True, normalize_embeddings=True).tolist()
