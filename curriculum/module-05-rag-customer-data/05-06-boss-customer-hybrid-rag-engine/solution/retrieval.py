from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal, Protocol

from chunking import TextChunk, chunk_document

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


@dataclass(frozen=True)
class _IndexedEntry:
    chunk: TextChunk
    tenant_id: str
    visibility: Visibility
    allowed_roles: frozenset[str]
    entities: frozenset[str]
    embedding: tuple[float, ...]


def is_authorized(
    tenant_id: str,
    visibility: Visibility,
    allowed_roles: frozenset[str],
    principal: Principal,
) -> bool:
    """Fail-closed ACL check enforcing tenant isolation, visibility, and roles."""
    if not principal.tenant_id.strip() or not tenant_id.strip():
        return False
    if tenant_id != principal.tenant_id:
        return False
    if visibility == "public":
        return True
    if visibility == "internal":
        if not principal.roles:
            return False
        if allowed_roles:
            return bool(principal.roles & allowed_roles)
        return True
    if visibility == "restricted":
        return bool(allowed_roles) and bool(principal.roles & allowed_roles)
    return False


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
        if k1 <= 0.0:
            raise ValueError("k1 must be positive")
        if not 0.0 <= b <= 1.0:
            raise ValueError("b must be between 0.0 and 1.0")
        if rrf_k < 1:
            raise ValueError("rrf_k must be >= 1")
        self.embedder = embedder
        self.k1 = k1
        self.b = b
        self.rrf_k = rrf_k
        self._entries: list[_IndexedEntry] = []
        self._seen_ids: set[str] = set()
        self._dim: int | None = None
        self._entity_graph: dict[str, dict[str, set[str]]] = defaultdict(
            lambda: defaultdict(set)
        )

    def add_entity_link(self, tenant_id: str, entity_a: str, entity_b: str) -> None:
        """Register a tenant-scoped undirected 1-hop entity link for GraphRAG boosting."""
        clean_tenant = tenant_id.strip()
        a = entity_a.strip().lower()
        b = entity_b.strip().lower()
        if not clean_tenant or not a or not b:
            raise ValueError("tenant_id, entity_a, and entity_b must be non-empty")
        self._entity_graph[clean_tenant][a].add(b)
        self._entity_graph[clean_tenant][b].add(a)

    def ingest_document(
        self,
        doc: TenantDocument,
        *,
        max_chars: int = 280,
        overlap_sentences: int = 1,
    ) -> list[TextChunk]:
        """Chunk, embed, and store a TenantDocument after ACL metadata validation."""
        if not doc.tenant_id.strip():
            raise ValueError("doc.tenant_id must be non-empty")
        if doc.visibility not in VALID_VISIBILITIES:
            raise ValueError(f"Invalid visibility: {doc.visibility}")

        norm_entities = frozenset(e.strip().lower() for e in doc.entities if e.strip())
        chunks = chunk_document(
            doc.doc_id,
            doc.text,
            max_chars=max_chars,
            overlap_sentences=overlap_sentences,
            context_prefix=doc.context_prefix,
        )
        for chunk in chunks:
            if chunk.chunk_id in self._seen_ids:
                raise ValueError(f"Duplicate chunk_id: {chunk.chunk_id}")
            emb = tuple(float(v) for v in self.embedder.embed(chunk.text))
            if not emb:
                raise ValueError(f"Empty embedding for {chunk.chunk_id}")
            if self._dim is None:
                self._dim = len(emb)
            elif len(emb) != self._dim:
                raise ValueError(f"Embedding dimension mismatch for {chunk.chunk_id}")
            self._seen_ids.add(chunk.chunk_id)
            self._entries.append(
                _IndexedEntry(
                    chunk=chunk,
                    tenant_id=doc.tenant_id,
                    visibility=doc.visibility,
                    allowed_roles=doc.allowed_roles,
                    entities=norm_entities,
                    embedding=emb,
                )
            )
        return chunks

    def search(
        self,
        principal: Principal,
        query: str,
        *,
        top_k: int = 5,
        entity_boost: float = 0.02,
    ) -> list[RetrievalHit]:
        """Filter authorized chunks BEFORE BM25, cosine similarity, RRF fusion, and entity-link boost."""
        if not principal.tenant_id.strip():
            raise ValueError("principal.tenant_id must be non-empty")
        if top_k < 1:
            raise ValueError("top_k must be >= 1")
        if entity_boost < 0.0:
            raise ValueError("entity_boost must be >= 0.0")

        candidates = [
            entry
            for entry in self._entries
            if is_authorized(
                entry.tenant_id,
                entry.visibility,
                entry.allowed_roles,
                principal,
            )
        ]
        if not candidates:
            return []

        query_emb = tuple(float(v) for v in self.embedder.embed(query))
        if self._dim is not None and len(query_emb) != self._dim:
            raise ValueError(
                f"Query embedding dimension mismatch: {len(query_emb)} != {self._dim}"
            )

        tokenized_docs = [tokenize(e.chunk.text) for e in candidates]
        tfs = [Counter(toks) for toks in tokenized_docs]
        doc_lens = [len(toks) for toks in tokenized_docs]
        n_docs = len(candidates)
        avgdl = sum(doc_lens) / n_docs if n_docs else 0.0

        df_counts: Counter[str] = Counter()
        for tf in tfs:
            for term in tf:
                df_counts[term] += 1

        q_terms = list(dict.fromkeys(tokenize(query)))
        bm25_scores: list[float] = []
        for idx in range(n_docs):
            dl = doc_lens[idx]
            if dl == 0 or avgdl <= 0.0:
                bm25_scores.append(0.0)
                continue
            tf_map = tfs[idx]
            total = 0.0
            for term in q_terms:
                tf = tf_map.get(term, 0)
                if tf == 0:
                    continue
                df = df_counts.get(term, 0)
                idf = math.log((n_docs - df + 0.5) / (df + 0.5) + 1.0)
                denom = tf + self.k1 * (1.0 - self.b + self.b * (dl / avgdl))
                total += idf * ((tf * (self.k1 + 1.0)) / denom)
            bm25_scores.append(total)

        vector_scores = [cosine_similarity(query_emb, e.embedding) for e in candidates]

        bm25_order = sorted(
            (i for i, s in enumerate(bm25_scores) if s > 0.0),
            key=lambda i: (-bm25_scores[i], candidates[i].chunk.chunk_id),
        )
        bm25_ranks = {i: rank for rank, i in enumerate(bm25_order, start=1)}

        vector_order = sorted(
            range(n_docs),
            key=lambda i: (-vector_scores[i], candidates[i].chunk.chunk_id),
        )
        vector_ranks = {i: rank for rank, i in enumerate(vector_order, start=1)}

        tenant_graph = self._entity_graph.get(principal.tenant_id, {})
        expanded_entities: set[str] = set()
        for q_tok in q_terms:
            expanded_entities.add(q_tok)
            expanded_entities.update(tenant_graph.get(q_tok, set()))

        hits: list[RetrievalHit] = []
        for idx, entry in enumerate(candidates):
            b_rank = bm25_ranks.get(idx)
            v_rank = vector_ranks[idx]
            boost = (
                entity_boost
                if (entity_boost > 0.0 and (entry.entities & expanded_entities))
                else 0.0
            )
            rrf = (
                (1.0 / (self.rrf_k + b_rank) if b_rank is not None else 0.0)
                + (1.0 / (self.rrf_k + v_rank))
                + boost
            )
            hits.append(
                RetrievalHit(
                    chunk=entry.chunk,
                    tenant_id=entry.tenant_id,
                    rrf_score=rrf,
                    bm25_score=bm25_scores[idx],
                    vector_score=vector_scores[idx],
                    graph_boost=boost,
                )
            )

        hits.sort(
            key=lambda h: (
                -h.rrf_score,
                -h.bm25_score,
                -h.vector_score,
                h.chunk.chunk_id,
            )
        )
        return hits[:top_k]
