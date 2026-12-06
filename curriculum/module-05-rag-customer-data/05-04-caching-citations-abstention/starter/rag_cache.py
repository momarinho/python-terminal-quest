from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from grounded_verifier import GroundingReport


class Embedder(Protocol):
    """Offline embedding provider protocol."""

    def embed(self, text: str) -> tuple[float, ...]: ...


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    """Compute cosine similarity between two equal-length vectors."""
    if len(a) != len(b):
        raise ValueError(f"Vector dimension mismatch: {len(a)} != {len(b)}")
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    denom = norm_a * norm_b
    return dot / denom if denom > 0.0 else 0.0


class EmbeddingCache:
    """Deduplicating in-memory cache for whitespace-normalized text embeddings."""

    def __init__(self, embedder: Embedder) -> None:
        self._embedder = embedder
        self.hits = 0
        self.misses = 0

    def get_or_embed(self, text: str) -> tuple[float, ...]:
        """Return cached embedding for normalized text, or compute and cache it."""
        _ = text
        raise NotImplementedError("Implement EmbeddingCache.get_or_embed")


@dataclass(frozen=True)
class SemanticCacheEntry:
    tenant_id: str
    roles: frozenset[str]
    query: str
    query_embedding: tuple[float, ...]
    report: GroundingReport


class SemanticCache:
    """Tenant- and role-partitioned semantic cache for verified GroundingReports."""

    def __init__(self, *, similarity_threshold: float = 0.90) -> None:
        if not 0.0 < similarity_threshold <= 1.0:
            raise ValueError("similarity_threshold must be in (0.0, 1.0]")
        self.similarity_threshold = similarity_threshold

    def store(
        self,
        tenant_id: str,
        roles: frozenset[str],
        query: str,
        query_embedding: Sequence[float],
        report: GroundingReport,
    ) -> None:
        """Store a verified, non-abstained GroundingReport in the (tenant_id, roles) partition."""
        _ = (tenant_id, roles, query, query_embedding, report)
        raise NotImplementedError("Implement SemanticCache.store")

    def lookup(
        self,
        tenant_id: str,
        roles: frozenset[str],
        query_embedding: Sequence[float],
    ) -> GroundingReport | None:
        """Return the highest-similarity cached GroundingReport >= threshold within (tenant_id, roles)."""
        _ = (tenant_id, roles, query_embedding)
        raise NotImplementedError("Implement SemanticCache.lookup")
