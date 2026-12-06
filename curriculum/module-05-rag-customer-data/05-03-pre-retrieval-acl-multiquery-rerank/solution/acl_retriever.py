from __future__ import annotations

import math
import re
from collections import Counter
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
    if not principal.tenant_id.strip() or not chunk.tenant_id.strip():
        return False
    if chunk.tenant_id != principal.tenant_id:
        return False

    if chunk.visibility == "public":
        return True
    if chunk.visibility == "internal":
        if not principal.roles:
            return False
        if chunk.allowed_roles:
            return bool(principal.roles & chunk.allowed_roles)
        return True
    if chunk.visibility == "restricted":
        return bool(chunk.allowed_roles) and bool(principal.roles & chunk.allowed_roles)
    return False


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
        self._chunks: list[AclDocumentChunk] = []
        self._seen_ids: set[str] = set()
        self._dim: int | None = None

    def add_chunks(self, chunks: Sequence[AclDocumentChunk]) -> None:
        """Validate all chunks atomically and store tenant document chunks."""
        expected_dim = self._dim
        batch_ids: set[str] = set()
        validated: list[AclDocumentChunk] = []
        for chunk in chunks:
            if not chunk.tenant_id.strip():
                raise ValueError(f"Blank tenant_id for chunk {chunk.chunk_id}")
            if chunk.visibility not in VALID_VISIBILITIES:
                raise ValueError(f"Invalid visibility: {chunk.visibility}")
            if not chunk.embedding:
                raise ValueError(f"Empty embedding for chunk {chunk.chunk_id}")
            if expected_dim is None:
                expected_dim = len(chunk.embedding)
            elif len(chunk.embedding) != expected_dim:
                raise ValueError(f"Embedding dimension mismatch for {chunk.chunk_id}")
            if chunk.chunk_id in self._seen_ids or chunk.chunk_id in batch_ids:
                raise ValueError(f"Duplicate chunk_id: {chunk.chunk_id}")
            batch_ids.add(chunk.chunk_id)
            validated.append(chunk)

        self._dim = expected_dim
        self._seen_ids.update(batch_ids)
        self._chunks.extend(validated)

    def authorized_chunks(self, principal: Principal) -> list[AclDocumentChunk]:
        """Return only chunks authorized for principal."""
        return [c for c in self._chunks if is_chunk_authorized(c, principal)]

    def search(
        self,
        principal: Principal,
        query: str,
        query_embedding: Sequence[float],
        *,
        top_k: int = 5,
    ) -> list[AclRetrievalResult]:
        """Filter authorized chunks BEFORE computing BM25, cosine similarity, and RRF."""
        if not principal.tenant_id.strip():
            raise ValueError("principal.tenant_id must be non-empty")
        if top_k < 1:
            raise ValueError("top_k must be >= 1")
        if self._dim is not None and len(query_embedding) != self._dim:
            raise ValueError(
                f"Query embedding dimension mismatch: {len(query_embedding)} != {self._dim}"
            )

        candidates = self.authorized_chunks(principal)
        if not candidates:
            return []

        tokenized_docs = [tokenize(c.text) for c in candidates]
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

        vector_scores = [
            cosine_similarity(query_embedding, c.embedding) for c in candidates
        ]

        bm25_order = sorted(
            (i for i, s in enumerate(bm25_scores) if s > 0.0),
            key=lambda i: (-bm25_scores[i], candidates[i].chunk_id),
        )
        bm25_ranks = {i: rank for rank, i in enumerate(bm25_order, start=1)}

        vector_order = sorted(
            range(n_docs),
            key=lambda i: (-vector_scores[i], candidates[i].chunk_id),
        )
        vector_ranks = {i: rank for rank, i in enumerate(vector_order, start=1)}

        results: list[AclRetrievalResult] = []
        for idx, chunk in enumerate(candidates):
            b_rank = bm25_ranks.get(idx)
            v_rank = vector_ranks[idx]
            rrf = (1.0 / (self.rrf_k + b_rank) if b_rank is not None else 0.0) + (
                1.0 / (self.rrf_k + v_rank)
            )
            results.append(
                AclRetrievalResult(
                    chunk=chunk,
                    rrf_score=rrf,
                    bm25_score=bm25_scores[idx],
                    vector_score=vector_scores[idx],
                )
            )

        results.sort(
            key=lambda r: (
                -r.rrf_score,
                -r.bm25_score,
                -r.vector_score,
                r.chunk.chunk_id,
            )
        )
        return results[:top_k]

    def multi_query_search(
        self,
        principal: Principal,
        query_variants: Sequence[tuple[str, Sequence[float]]],
        *,
        per_query_k: int = 5,
        top_k: int = 5,
    ) -> list[AclRetrievalResult]:
        """Run ACL-isolated search per query variant and fuse ranked lists via RRF."""
        if not principal.tenant_id.strip():
            raise ValueError("principal.tenant_id must be non-empty")
        if not query_variants:
            raise ValueError("query_variants must be non-empty")
        if per_query_k < 1 or top_k < 1:
            raise ValueError("per_query_k and top_k must be >= 1")

        fused_rrf: dict[str, float] = {}
        best_bm25: dict[str, float] = {}
        best_vec: dict[str, float] = {}
        chunks_by_id: dict[str, AclDocumentChunk] = {}

        for q_text, q_emb in query_variants:
            variant_results = self.search(principal, q_text, q_emb, top_k=per_query_k)
            for rank, res in enumerate(variant_results, start=1):
                cid = res.chunk.chunk_id
                chunks_by_id[cid] = res.chunk
                fused_rrf[cid] = fused_rrf.get(cid, 0.0) + 1.0 / (self.rrf_k + rank)
                best_bm25[cid] = max(best_bm25.get(cid, 0.0), res.bm25_score)
                best_vec[cid] = max(best_vec.get(cid, float("-inf")), res.vector_score)

        merged = [
            AclRetrievalResult(
                chunk=chunks_by_id[cid],
                rrf_score=fused_rrf[cid],
                bm25_score=best_bm25[cid],
                vector_score=best_vec[cid],
            )
            for cid in chunks_by_id
        ]
        merged.sort(
            key=lambda r: (
                -r.rrf_score,
                -r.bm25_score,
                -r.vector_score,
                r.chunk.chunk_id,
            )
        )
        return merged[:top_k]

    def rerank(
        self,
        query: str,
        candidates: Sequence[AclRetrievalResult],
        reranker: Reranker,
        *,
        top_k: int = 5,
    ) -> list[AclRetrievalResult]:
        """Score shortlist candidates with Reranker and sort by (-rerank_score, -rrf_score, chunk_id)."""
        if top_k < 1:
            raise ValueError("top_k must be >= 1")
        if not candidates:
            return []

        scored = [
            AclRetrievalResult(
                chunk=res.chunk,
                rrf_score=res.rrf_score,
                bm25_score=res.bm25_score,
                vector_score=res.vector_score,
                rerank_score=float(reranker.score(query, res.chunk.text)),
            )
            for res in candidates
        ]
        scored.sort(
            key=lambda r: (
                -(r.rerank_score if r.rerank_score is not None else float("-inf")),
                -r.rrf_score,
                r.chunk.chunk_id,
            )
        )
        return scored[:top_k]

    def build_context_window(
        self,
        results: Sequence[AclRetrievalResult],
        *,
        max_chars: int = 1200,
    ) -> str:
        """Format authorized results into a bounded [chunk_id] context string."""
        if max_chars <= 0:
            raise ValueError("max_chars must be > 0")
        parts: list[str] = []
        used = 0
        for res in results:
            block = f"[{res.chunk.chunk_id}] {res.chunk.text}"
            sep = 2 if parts else 0
            if used + sep + len(block) <= max_chars:
                parts.append(block)
                used += sep + len(block)
            elif not parts:
                parts.append(block[:max_chars])
                break
            else:
                break
        return "\n\n".join(parts)
