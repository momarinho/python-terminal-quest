from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass

from chunker import TextChunk

TOKEN_RE = re.compile(r"[a-z0-9_]+")


def tokenize(text: str) -> list[str]:
    """Extract lowercase alphanumeric/underscore tokens for BM25 indexing."""
    return TOKEN_RE.findall(text.lower())


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    """Compute cosine similarity between two equal-length dense vectors."""
    if len(a) != len(b):
        raise ValueError(f"Vector dimension mismatch: {len(a)} != {len(b)}")
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    denom = norm_a * norm_b
    return dot / denom if denom > 0.0 else 0.0


@dataclass(frozen=True)
class HybridSearchResult:
    chunk: TextChunk
    rrf_score: float
    bm25_score: float
    vector_score: float
    bm25_rank: int | None
    vector_rank: int | None


class HybridIndex:
    """Offline hybrid index combining Okapi BM25, cosine similarity, and RRF."""

    def __init__(self, *, k1: float = 1.5, b: float = 0.75, rrf_k: int = 60) -> None:
        if k1 <= 0.0:
            raise ValueError("k1 must be positive")
        if not 0.0 <= b <= 1.0:
            raise ValueError("b must be between 0.0 and 1.0")
        if rrf_k < 1:
            raise ValueError("rrf_k must be >= 1")
        self.k1 = k1
        self.b = b
        self.rrf_k = rrf_k

    def add_chunks(self, items: Sequence[tuple[TextChunk, Sequence[float]]]) -> None:
        """Index (TextChunk, embedding) pairs after validating dimensions and unique IDs."""
        _ = items
        raise NotImplementedError("Implement HybridIndex.add_chunks")

    def bm25_score(self, query_tokens: Sequence[str], chunk_idx: int) -> float:
        """Compute Okapi BM25 score for chunk at chunk_idx over unique query tokens."""
        _ = (query_tokens, chunk_idx)
        raise NotImplementedError("Implement HybridIndex.bm25_score")

    def search(
        self,
        query: str,
        query_embedding: Sequence[float],
        *,
        top_k: int = 5,
    ) -> list[HybridSearchResult]:
        """Run BM25 + vector search and fuse ranks via Reciprocal Rank Fusion (RRF)."""
        _ = (query, query_embedding, top_k)
        raise NotImplementedError("Implement HybridIndex.search")
