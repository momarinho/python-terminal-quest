from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal, Protocol

from chunking import TextChunk

Visibility = Literal["public", "internal", "restricted"]
VALID_VISIBILITIES = frozenset({"public", "internal", "restricted"})
TOKEN_RE = re.compile(r"[a-z0-9_]+")


def tokenize(text: str) -> list[str]:
    """Extract lowercase alphanumeric/underscore tokens."""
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


class Embedder(Protocol):
    def embed(self, text: str) -> Sequence[float]: ...


@dataclass(frozen=True)
class Principal:
    tenant_id: str
    roles: frozenset[str] = field(default_factory=frozenset)


@dataclass(frozen=True)
class TenantDocument:
    doc_id: str
    tenant_id: str
    visibility: Visibility
    allowed_roles: frozenset[str]
    text: str
    context_prefix: str = ""
    entities: frozenset[str] = field(default_factory=frozenset)


@dataclass(frozen=True)
class RetrievalHit:
    chunk: TextChunk
    tenant_id: str
    rrf_score: float
    bm25_score: float
    vector_score: float
    graph_boost: float = 0.0


def is_authorized(
    tenant_id: str,
    visibility: Visibility,
    allowed_roles: frozenset[str],
    principal: Principal,
) -> bool:
    """Fail-closed ACL check enforcing tenant isolation, visibility, and roles."""
    _ = (tenant_id, visibility, allowed_roles, principal)
    raise NotImplementedError("Implement is_authorized")


class MultiTenantHybridIndex:
    """Multi-tenant hybrid index enforcing pre-retrieval ACL isolation and mini GraphRAG boost."""

    def __init__(
        self,
        embedder: Embedder,
        *,
        k1: float = 1.5,
        b: float = 0.75,
        rrf_k: int = 60,
    ) -> None:
        self.embedder = embedder
        self.k1 = k1
        self.b = b
        self.rrf_k = rrf_k

    def add_entity_link(self, tenant_id: str, entity_a: str, entity_b: str) -> None:
        """Register a tenant-scoped undirected 1-hop entity link for GraphRAG boosting."""
        _ = (tenant_id, entity_a, entity_b)
        raise NotImplementedError("Implement MultiTenantHybridIndex.add_entity_link")

    def ingest_document(
        self,
        doc: TenantDocument,
        *,
        max_chars: int = 280,
        overlap_sentences: int = 1,
    ) -> list[TextChunk]:
        """Chunk, embed, and store a TenantDocument after ACL metadata validation."""
        _ = (doc, max_chars, overlap_sentences)
        raise NotImplementedError("Implement MultiTenantHybridIndex.ingest_document")

    def search(
        self,
        principal: Principal,
        query: str,
        *,
        top_k: int = 5,
        entity_boost: float = 0.02,
    ) -> list[RetrievalHit]:
        """Filter authorized chunks BEFORE BM25, cosine similarity, RRF fusion, and entity-link boost."""
        _ = (principal, query, top_k, entity_boost)
        raise NotImplementedError("Implement MultiTenantHybridIndex.search")
