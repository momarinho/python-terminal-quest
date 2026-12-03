from __future__ import annotations

import math
from typing import Protocol

from chunker import DocChunk


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


def cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return max(0.0, dot / (norm_a * norm_b))


class HybridRetriever:
    def __init__(self, chunks: list[DocChunk], embedder: Embedder) -> None:
        self._chunks = list(chunks)
        self._embedder = embedder
        self._vectors = embedder.embed([c.text for c in self._chunks]) if self._chunks else []

    def search(self, query: str, top_k: int = 3, alpha: float = 0.6) -> list[tuple[DocChunk, float]]:
        # TODO: Combine alpha * cosine + (1 - alpha) * lexical keyword score, return top_k descending
        raise NotImplementedError("TODO: HybridRetriever.search")
