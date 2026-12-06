from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal, Protocol

Visibility = Literal["public", "internal", "restricted"]
VALID_VISIBILITIES = frozenset({"public", "internal", "restricted"})
TOKEN_RE = re.compile(r"[a-z0-9_]+")


def tokenize(text: str) -> list[str]:
    """Extract lowercase alphanumeric/underscore tokens for BM25 scoring."""
    return TOKEN_RE.findall(text.lower())


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    """Compute cosine similarity between two equal-length vectors."""
    if len(a) != len(b):
        raise ValueError(f"Vector dimension mismatch: {len(a)} != {len(b)}")
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    denom = norm_a * norm_b
    return dot / denom if denom > 0.0 else 0.0


@dataclass(frozen=True)
class Principal:
    tenant_id: str
    roles: frozenset[str] = field(default_factory=frozenset)


@dataclass(frozen=True)
class AclDocumentChunk:
    chunk_id: str
    doc_id: str
    tenant_id: str
    visibility: Visibility
    allowed_roles: frozenset[str]
    text: str
    embedding: tuple[float, ...]


@dataclass(frozen=True)
class AclRetrievalResult:
    chunk: AclDocumentChunk
    rrf_score: float
    bm25_score: float
    vector_score: float
    rerank_score: float | None = None


class Reranker(Protocol):
    """Stage-2 reranker protocol scoring (query, chunk_text) relevance."""

    def score(self, query: str, text: str) -> float: ...


def is_chunk_authorized(chunk: AclDocumentChunk, principal: Principal) -> bool:
    """Fail-closed ACL check enforcing tenant isolation, visibility, and role intersection."""
    _ = (chunk, principal)
    raise NotImplementedError("Implement is_chunk_authorized")


class MultiTenantRetriever:
    """Hybrid retriever enforcing strict pre-retrieval multi-tenant ACL isolation."""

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

    def add_chunks(self, chunks: Sequence[AclDocumentChunk]) -> None:
        """Validate all chunks atomically and store tenant document chunks."""
        _ = chunks
        raise NotImplementedError("Implement MultiTenantRetriever.add_chunks")

    def authorized_chunks(self, principal: Principal) -> list[AclDocumentChunk]:
        """Return only chunks authorized for principal."""
        _ = principal
        raise NotImplementedError("Implement MultiTenantRetriever.authorized_chunks")

    def search(
        self,
        principal: Principal,
        query: str,
        query_embedding: Sequence[float],
        *,
        top_k: int = 5,
    ) -> list[AclRetrievalResult]:
        """Filter authorized chunks BEFORE computing BM25, cosine similarity, and RRF."""
        _ = (principal, query, query_embedding, top_k)
        raise NotImplementedError("Implement MultiTenantRetriever.search")

    def multi_query_search(
        self,
        principal: Principal,
        query_variants: Sequence[tuple[str, Sequence[float]]],
        *,
        per_query_k: int = 5,
        top_k: int = 5,
    ) -> list[AclRetrievalResult]:
        """Run ACL-isolated search per query variant and fuse ranked lists via RRF."""
        _ = (principal, query_variants, per_query_k, top_k)
        raise NotImplementedError("Implement MultiTenantRetriever.multi_query_search")

    def rerank(
        self,
        query: str,
        candidates: Sequence[AclRetrievalResult],
        reranker: Reranker,
        *,
        top_k: int = 5,
    ) -> list[AclRetrievalResult]:
        """Score shortlist candidates with Reranker and sort by (-rerank_score, -rrf_score, chunk_id)."""
        _ = (query, candidates, reranker, top_k)
        raise NotImplementedError("Implement MultiTenantRetriever.rerank")

    def build_context_window(
        self,
        results: Sequence[AclRetrievalResult],
        *,
        max_chars: int = 1200,
    ) -> str:
        """Format authorized results into a bounded [chunk_id] context string."""
        _ = (results, max_chars)
        raise NotImplementedError("Implement MultiTenantRetriever.build_context_window")
