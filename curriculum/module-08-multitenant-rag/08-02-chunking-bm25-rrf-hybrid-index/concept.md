## Deterministic Sentence Chunking & BM25 + Vector RRF Hybrid Index

Reliable retrieval starts with clean document segmentation and rank-based hybrid fusion—because **retrieval bounds generation**.

### FDE Production Context & Failure Modes
- **Why naive fixed slicing fails:** Arbitrary character offsets slice mid-sentence, mid-table, and mid-clause, stranding pronouns (`"this limit"`, `"the company"`) without their subjects and silently collapsing both lexical and dense recall.
- **Chunking hierarchy & sizing discipline:** In production, strip noisy PDF headers/footers first, preserve heading paths (`Doc > Section`) via contextual prefixes before indexing **both** BM25 postings and embeddings (zero query-time latency penalty), and target 10–20% overlap (`50–100` tokens on 500-token policy chunks). Match granularity to answer shape (`200–300` tokens for FAQs, `500–800` for policies/procedures, `1000–1500` parent expansion for deep manuals), and never exceed the embedding model's token limit (silent truncation drops tail facts). Any change to chunk size, overlap, or embedding model invalidates the index and forces full re-indexing.
- **When to skip semantic/agentic chunking:** Embedding-similarity splitters are slow, threshold-sensitive, and erratic on uniform prose; LLM agentic chunking is non-deterministic and too expensive for bulk corpora (reserve it for small sets of complex tables or contracts).
- **Why BM25 + RRF complements dense search:** Okapi BM25 uses inverted posting lists (zero GPU/training overhead), solving common-word dominance (`IDF`), keyword stuffing (`k1` saturation), and long-doc bias (`b` normalization) for exact SKUs (`SKU-48217`), error codes (`ERR_500`), and clause numbers (`14.2.b`), while dense vectors bridge paraphrases and synonyms. Never add raw BM25 (`[0, ∞)`) to cosine (`[0, 1]`): unbounded BM25 crushes semantic signals. Scale-free **RRF (`k = 60`)** promotes consensus chunks appearing near the top of both lists without score-normalization fragility.

### Production Scaling Nuances: Small-to-Big, Query Expansion & Reranking
In this stage you implement the **deterministic Stage-1 offline core** (`chunker.py` and `hybrid_index.py`) with zero external LLM or cross-encoder dependencies. In production deployments, teams layer three targeted upgrades on top of this same foundation:
- **Contextual summaries & small-to-big parent expansion:** Rather than relying solely on static structural headers (`context_prefix`), ingestion pipelines can prepend a 50–100 token LLM situating summary (with prompt caching) before computing both BM25 postings and embeddings. When policies or manuals contain multi-paragraph rules and exceptions, **small-to-big** indexing matches sharp child chunks (~200–300 tokens) in Stage 1, then deduplicates and expands to the parent section (or adjacent `doc_id:idx` neighbors) before generation.
- **Query expansion (rewriting & Multi-Query RRF):** Single-shot search can miss conversational coreferences (`"And what about Basic?"`) or multi-part comparisons (`"compare A and B"`). Standalone query rewriting resolves coreference, while **Multi-Query (RAG-Fusion)** generates `n ≈ 3` query angles and merges their ranked lists using the exact same RRF (`k = 60`) rule. Skip query expansion on crisp SKU/error-code lookups to avoid extra pre-search LLM latency and entity/version drift.
- **Stage-2 cross-encoder reranking:** Bi-encoders encode query and chunk independently, missing fine token interactions and negation (`"not covered"`). Running a cross-encoder (`O(N)` joint `[query; chunk]` attention) over a **bounded Stage-1 shortlist** (`30–200` candidates down to top `5–10`) captures those nuances within a tight p95 latency budget.

### 1. Behavioral Contracts: Deterministic Sentence Chunking (`chunker.py`)
- **`TextChunk`:** Frozen dataclass with fields `chunk_id: str`, `doc_id: str`, `index: int`, `text: str`, and `context_prefix: str = ""`.
- **`split_sentences(text: str) -> list[str]`:**
  - *Normalization invariant:* Collapse all whitespace runs (spaces, tabs, newlines) into single spaces and trim outer whitespace; return `[]` if blank.
  - *Boundary invariant:* Split on terminal sentence punctuation (`.`, `!`, `?`) followed by whitespace (`SENTENCE_SPLIT_RE`), trimming each segment and omitting empty strings.
- **`chunk_document(doc_id: str, text: str, *, max_chars: int = 280, overlap_sentences: int = 1, context_prefix: str = "") -> list[TextChunk]`:**
  - *Validation invariant:* Raise `ValueError` if `doc_id` is blank after stripping, `max_chars <= 0`, or `overlap_sentences < 0`. Return `[]` if `text` yields no sentences.
  - *Greedy packing & no-truncation invariant:* Pack consecutive whole sentences separated by single spaces while the packed body stays within `max_chars`. If a single sentence alone exceeds `max_chars`, emit it intact as its own chunk—never truncate or drop a sentence.
  - *Overlap & forward-progress invariant:* Retain up to `overlap_sentences` trailing sentences from the emitted chunk as the start of the next chunk whenever more sentences remain, while strictly advancing by at least `1` sentence per chunk so large `overlap_sentences` values never stall progress.
  - *Contextual prefix & ID invariant:* When `context_prefix` is non-blank after stripping, store the stripped string in `chunk.context_prefix` and prepend it to `chunk.text` followed by a single newline (`\n`) before the packed body (`max_chars` constrains the sentence body, not the prefix). Assign sequential 0-based `index` values and `chunk_id` formatted as `<stripped_doc_id>:<index>`.

### 2. Behavioral Contracts: Hybrid Retrieval with Okapi BM25 & RRF (`hybrid_index.py`)
- **`tokenize(text: str) -> list[str]`** and **`cosine_similarity(a, b) -> float`** are provided in `hybrid_index.py`.
- **`HybridSearchResult`:** Frozen dataclass with `chunk: TextChunk`, `rrf_score: float`, `bm25_score: float`, `vector_score: float`, `bm25_rank: int | None`, and `vector_rank: int | None`.
- **`HybridIndex(k1: float = 1.5, b: float = 0.75, rrf_k: int = 60)`:**
  - *Parameter invariant:* Reject `k1 <= 0`, `b` outside `[0.0, 1.0]`, or `rrf_k < 1` with `ValueError`.
  - **`add_chunks(items)`:** Accept `(TextChunk, Sequence[float])` pairs; raise `ValueError` on empty embeddings, embedding dimension mismatch against previously indexed chunks, or duplicate `chunk_id`.
  - **`bm25_score(query_tokens, chunk_idx) -> float`:**
    - Return `0.0` when the corpus is empty, `chunk_idx` is out of bounds, or the chunk (or corpus average) has zero tokens.
    - Score **unique** query terms once each (deduplicated in first-seen order) using the non-negative Okapi BM25 formulation over corpus size `N`, document frequency `df(t)`, term frequency `tf`, document length `dl`, and average document length `avgdl`:
      - `idf(t) = ln((N - df(t) + 0.5) / (df(t) + 0.5) + 1)`
      - `tf_norm = (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * (dl / avgdl)))`
  - **`search(query, query_embedding, *, top_k: int = 5) -> list[HybridSearchResult]`:**
    - *Validation & empty-corpus invariant:* Raise `ValueError` if `top_k < 1` or if a non-empty corpus sees a `query_embedding` dimension mismatch. Return `[]` immediately when the corpus is empty.
    - *Separate 1-based ranking invariant:*
      - `bm25_rank` is 1-based over **only** chunks with `bm25_score > 0` (ordered by descending `bm25_score`, tie-broken by ascending `chunk.chunk_id`). Chunks with `bm25_score == 0.0` get `bm25_rank = None` and contribute `0.0` to RRF.
      - `vector_rank` is 1-based over **all** indexed chunks (ordered by descending `vector_score`, tie-broken by ascending `chunk.chunk_id`).
    - *RRF fusion & deterministic ordering invariant:* Compute `rrf_score` as the sum of `1 / (rrf_k + rank)` across present ranks, and return up to `top_k` results sorted by descending `rrf_score`, then descending `bm25_score`, then descending `vector_score`, then ascending `chunk.chunk_id`.

## Recommended FDE Reading
- [Contextual retrieval in AI systems — Anthropic](https://www.anthropic.com/research/contextual-retrieval)
- [Chapter 12. Full Text Search — PostgreSQL Docs](https://www.postgresql.org/docs/current/textsearch.html)
- [How to Chunk Documents for RAG? Chunking Strategies Explained](https://outcomeschool.com/blog/chunking-strategies-for-rag)
- [How does Hybrid Search work?](https://outcomeschool.com/blog/how-does-hybrid-search-work)
- [How do Query Rewriting and Multi-Query Retrieval work?](https://outcomeschool.com/blog/how-do-query-rewriting-and-multi-query-retrieval-work)
- [How does a Reranker work?](https://outcomeschool.com/blog/how-does-a-reranker-work)
