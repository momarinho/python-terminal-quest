## Deterministic Sentence Chunking & BM25 + Vector RRF Hybrid Index

Reliable retrieval starts with clean document segmentation and rank-based hybrid fusion.

### 1. Deterministic Sentence Chunking (`chunker.py`)
- **`TextChunk`:** Frozen dataclass with fields `chunk_id: str`, `doc_id: str`, `index: int`, `text: str`, and `context_prefix: str = ""`.
- **`split_sentences(text: str) -> list[str]`:** Collapse arbitrary whitespace with `" ".join(text.split())`, return `[]` if blank, and split on sentence boundaries (`re.split(r"(?<=[.!?])\s+", normalized)`), stripping/dropping empty strings.
- **`chunk_document(doc_id: str, text: str, *, max_chars: int = 280, overlap_sentences: int = 1, context_prefix: str = "") -> list[TextChunk]`:**
  - Validate non-blank `doc_id`, `max_chars > 0`, and `overlap_sentences >= 0` (`ValueError`).
  - Pack complete sentences into a chunk while `" ".join(current)` stays within `max_chars`. If a single sentence exceeds `max_chars`, emit it alone in its own chunk so no sentence is ever truncated or dropped.
  - Advance the sentence cursor by `max(1, len(current) - overlap_sentences)` so forward progress is always guaranteed even if `overlap_sentences >= len(current)`.
  - If `context_prefix.strip()` is non-empty, set `prefix = context_prefix.strip()` and store `text = f"{prefix}\n{body}"` and `context_prefix = prefix`.
  - Assign sequential 0-indexed IDs: `chunk_id = f"{doc_id.strip()}:{idx}"`.

### 2. Hybrid Retrieval with Okapi BM25 & RRF (`hybrid_index.py`)
- **`tokenize(text: str) -> list[str]`** and **`cosine_similarity(a, b) -> float`** are provided in `hybrid_index.py`.
- **`HybridSearchResult`:** Frozen dataclass with `chunk: TextChunk`, `rrf_score: float`, `bm25_score: float`, `vector_score: float`, `bm25_rank: int | None`, and `vector_rank: int | None`.
- **`HybridIndex(k1: float = 1.5, b: float = 0.75, rrf_k: int = 60)`:**
  - Validate `k1 > 0`, `0.0 <= b <= 1.0`, and `rrf_k >= 1` (`ValueError`).
  - **`add_chunks(items)`:** Accepts `(TextChunk, Sequence[float])` pairs; raises `ValueError` on empty embeddings, embedding dimension mismatch, or duplicate `chunk_id`.
  - **`bm25_score(query_tokens, chunk_idx)`:** Uses non-negative Okapi BM25 over unique query terms (`dict.fromkeys(query_tokens)`):
    - `idf(t) = math.log((N - df(t) + 0.5) / (df(t) + 0.5) + 1.0)`
    - `tf_norm = (tf * (k1 + 1.0)) / (tf + k1 * (1.0 - b + b * (dl / avgdl)))`
  - **`search(query, query_embedding, *, top_k: int = 5)`:**
    - Validate `top_k >= 1` and matching `query_embedding` dimension when non-empty (`ValueError`). Return `[]` on an empty corpus.
    - Rank chunks with `bm25_score > 0` by `(-bm25_score, chunk.chunk_id)` for 1-based `bm25_rank` (`None` if `bm25_score == 0.0`).
    - Rank all chunks by `(-vector_score, chunk.chunk_id)` for 1-based `vector_rank`.
    - Fuse ranks via Reciprocal Rank Fusion: `(1 / (rrf_k + bm25_rank) if bm25_rank else 0.0) + (1 / (rrf_k + vector_rank))`.
    - Return top `top_k` sorted by `(-rrf_score, -bm25_score, -vector_score, chunk.chunk_id)`.
