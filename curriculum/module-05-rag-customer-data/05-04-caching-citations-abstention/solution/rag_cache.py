from __future__ import annotations

import math
from collections import defaultdict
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
        self._cache: dict[str, tuple[float, ...]] = {}
        self.hits = 0
        self.misses = 0

    def get_or_embed(self, text: str) -> tuple[float, ...]:
        """Return cached embedding for normalized text, or compute and cache it."""
        key = " ".join(text.split())
        if not key:
            raise ValueError("text must be non-empty")
        cached = self._cache.get(key)
        if cached is not None:
            self.hits += 1
            return cached
        self.misses += 1
        vec = tuple(float(v) for v in self._embedder.embed(text))
        self._cache[key] = vec
        return vec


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
        self._partitions: dict[tuple[str, frozenset[str]], list[SemanticCacheEntry]] = defaultdict(list)

    def store(
        self,
        tenant_id: str,
        roles: frozenset[str],
        query: str,
        query_embedding: Sequence[float],
        report: GroundingReport,
    ) -> None:
        """Store a verified, non-abstained GroundingReport in the (tenant_id, roles) partition."""
        clean_tenant = tenant_id.strip()
        if not clean_tenant:
            raise ValueError("tenant_id must be non-empty")
        if not query_embedding:
            raise ValueError("query_embedding must be non-empty")
        if report.abstained or not report.grounded:
            return
        role_set = frozenset(roles)
        entry = SemanticCacheEntry(
            tenant_id=clean_tenant,
            roles=role_set,
            query=query,
            query_embedding=tuple(float(v) for v in query_embedding),
            report=report,
        )
        self._partitions[(clean_tenant, role_set)].append(entry)

    def lookup(
        self,
        tenant_id: str,
        roles: frozenset[str],
        query_embedding: Sequence[float],
    ) -> GroundingReport | None:
        """Return the highest-similarity cached GroundingReport >= threshold within (tenant_id, roles)."""
        clean_tenant = tenant_id.strip()
        if not clean_tenant:
            raise ValueError("tenant_id must be non-empty")
        if not query_embedding:
            raise ValueError("query_embedding must be non-empty")

        entries = self._partitions.get((clean_tenant, frozenset(roles)), [])
        best_sim = -1.0
        best_report: GroundingReport | None = None
        for entry in entries:
            sim = cosine_similarity(query_embedding, entry.query_embedding)
            if sim >= self.similarity_threshold and sim >= best_sim:
                best_sim = sim
                best_report = entry.report
        return best_report
