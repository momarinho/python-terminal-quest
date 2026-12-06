from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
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
    """Offline hybrid index combining an inverted index, Okapi BM25, cosine similarity, and RRF."""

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
        self._chunks: list[TextChunk] = []
        self._embeddings: list[tuple[float, ...]] = []
        self._postings: dict[str, dict[int, int]] = defaultdict(dict)
        self._doc_lengths: list[int] = []
        self._seen_ids: set[str] = set()
        self._dim: int | None = None

    def add_chunks(self, items: Sequence[tuple[TextChunk, Sequence[float]]]) -> None:
        """Index (TextChunk, embedding) pairs after validating dimensions and unique IDs."""
        for chunk, raw_emb in items:
            emb = tuple(float(v) for v in raw_emb)
            if not emb:
                raise ValueError(f"Empty embedding for chunk {chunk.chunk_id}")
            if self._dim is None:
                self._dim = len(emb)
            elif len(emb) != self._dim:
                raise ValueError(
                    f"Embedding dimension mismatch for {chunk.chunk_id}: {len(emb)} != {self._dim}"
                )
            if chunk.chunk_id in self._seen_ids:
                raise ValueError(f"Duplicate chunk_id: {chunk.chunk_id}")

            chunk_idx = len(self._chunks)
            tokens = tokenize(chunk.text)
            tf = Counter(tokens)
            self._seen_ids.add(chunk.chunk_id)
            self._chunks.append(chunk)
            self._embeddings.append(emb)
            self._doc_lengths.append(len(tokens))
            for term, count in tf.items():
                self._postings[term][chunk_idx] = count

    def bm25_score(self, query_tokens: Sequence[str], chunk_idx: int) -> float:
        """Compute Okapi BM25 score for chunk at chunk_idx over unique query tokens."""
        n_docs = len(self._chunks)
        if n_docs == 0 or not 0 <= chunk_idx < n_docs:
            return 0.0
        dl = self._doc_lengths[chunk_idx]
        if dl == 0:
            return 0.0
        avgdl = sum(self._doc_lengths) / n_docs
        if avgdl <= 0.0:
            return 0.0

        score = 0.0
        for term in dict.fromkeys(query_tokens):
            posting = self._postings.get(term)
            if not posting:
                continue
            tf = posting.get(chunk_idx, 0)
            if tf == 0:
                continue
            df = len(posting)
            idf = math.log((n_docs - df + 0.5) / (df + 0.5) + 1.0)
            denom = tf + self.k1 * (1.0 - self.b + self.b * (dl / avgdl))
            tf_norm = (tf * (self.k1 + 1.0)) / denom
            score += idf * tf_norm
        return score

    def search(
        self,
        query: str,
        query_embedding: Sequence[float],
        *,
        top_k: int = 5,
    ) -> list[HybridSearchResult]:
        """Run BM25 + vector search and fuse ranks via Reciprocal Rank Fusion (RRF)."""
        if top_k < 1:
            raise ValueError("top_k must be >= 1")
        if not self._chunks:
            return []
        if self._dim is not None and len(query_embedding) != self._dim:
            raise ValueError(
                f"Query embedding dimension mismatch: {len(query_embedding)} != {self._dim}"
            )

        q_tokens = tokenize(query)
        bm25_scores = [self.bm25_score(q_tokens, idx) for idx in range(len(self._chunks))]
        vector_scores = [
            cosine_similarity(query_embedding, emb) for emb in self._embeddings
        ]

        bm25_order = sorted(
            (idx for idx, s in enumerate(bm25_scores) if s > 0.0),
            key=lambda i: (-bm25_scores[i], self._chunks[i].chunk_id),
        )
        bm25_ranks = {idx: rank for rank, idx in enumerate(bm25_order, start=1)}

        vector_order = sorted(
            range(len(self._chunks)),
            key=lambda i: (-vector_scores[i], self._chunks[i].chunk_id),
        )
        vector_ranks = {idx: rank for rank, idx in enumerate(vector_order, start=1)}

        results: list[HybridSearchResult] = []
        for idx, chunk in enumerate(self._chunks):
            b_rank = bm25_ranks.get(idx)
            v_rank = vector_ranks[idx]
            rrf = (1.0 / (self.rrf_k + b_rank) if b_rank is not None else 0.0) + (
                1.0 / (self.rrf_k + v_rank)
            )
            results.append(
                HybridSearchResult(
                    chunk=chunk,
                    rrf_score=rrf,
                    bm25_score=bm25_scores[idx],
                    vector_score=vector_scores[idx],
                    bm25_rank=b_rank,
                    vector_rank=v_rank,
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
