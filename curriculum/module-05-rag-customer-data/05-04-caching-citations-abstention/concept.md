## Embedding Cache, Semantic Caching, Verified Citations & Abstention

Even with pre-retrieval ACL isolation, production RAG faces two critical risks: **latency/cost waste** on repeated queries and **hallucinated or leaked answers** from either the generator or an unpartitioned cache.

### FDE Production Framing & Failure Modes
- **Embedding Cache vs. Semantic Cache:** An **embedding cache** deduplicates exact (whitespace-normalized) text-to-vector calls so repeated queries or re-ingested chunks skip embedder calls. A **semantic cache** stores `(query_embedding, GroundingReport)` pairs and returns a cached verified report when `cosine_similarity >= threshold` (typically `0.85–0.95`), bypassing retrieval and generation entirely.
- **Semantic Cache Leakage & Threshold Traps:** A low threshold (`0.50`) causes catastrophic collisions across distinct entities. Worse, in multi-tenant RAG, an unpartitioned semantic cache leaks Tenant A's restricted answers to Tenant B. Every semantic cache lookup and store **must** be partitioned by `(tenant_id, roles)`, and **abstained** reports must never be cached.
- **Last-Line Verification Gate:** Post-generation citation verification (`[doc_id:idx]` existence) and per-sentence lexical grounding act as a deterministic circuit breaker: if any factual sentence lacks direct token support or cites a non-existent chunk, the engine **abstains** (`ABSTENTION_TEXT`) instead of shipping an unverified answer.

### 1. Behavioral Contracts: Caching (`rag_cache.py`)
- **`Embedder` (`Protocol`):** Defines `embed(self, text: str) -> tuple[float, ...]`.
- **`cosine_similarity(a, b) -> float`** is provided in `rag_cache.py`.
- **`EmbeddingCache(embedder: Embedder)`:**
  - Tracks `hits: int` and `misses: int` (both initialized to `0`).
  - **`get_or_embed(text: str) -> tuple[float, ...]`:** Normalize `text` via `" ".join(text.split())`. Raise `ValueError` if blank. On cache hit, increment `hits` and return the cached `tuple[float, ...]`. On cache miss, increment `misses`, call `embedder.embed(text)`, store the tuple, and return it.
- **`SemanticCacheEntry`:** Frozen dataclass with `tenant_id: str`, `roles: frozenset[str]`, `query: str`, `query_embedding: tuple[float, ...]`, and `report: GroundingReport`.
- **`SemanticCache(similarity_threshold: float = 0.90)`:**
  - Raise `ValueError` if `similarity_threshold <= 0.0` or `similarity_threshold > 1.0`.
  - **`store(tenant_id, roles, query, query_embedding, report) -> None`:**
    - Raise `ValueError` if `tenant_id.strip()` is blank or `query_embedding` is empty.
    - If `report.abstained` or `not report.grounded`, do **not** store the entry (never cache abstentions or unverified answers).
    - Partition entries strictly by `(tenant_id, frozenset(roles))`.
  - **`lookup(tenant_id, roles, query_embedding) -> GroundingReport | None`:**
    - Raise `ValueError` if `tenant_id.strip()` is blank or `query_embedding` is empty.
    - Search **only** the `(tenant_id, frozenset(roles))` partition. Compute `cosine_similarity(query_embedding, entry.query_embedding)` and return the `report` of the highest-similarity entry meeting `similarity >= similarity_threshold` (or `None` if none qualify).

### 2. Behavioral Contracts: Grounding & Citations (`grounded_verifier.py`)
- **`ABSTENTION_TEXT`**, **`CITATION_RE`**, **`SENTENCE_SPLIT_RE`**, **`TOKEN_RE`**, and **`STOPWORDS`** are provided in `grounded_verifier.py`.
- **`EvidenceChunk`:** Frozen dataclass with `chunk_id: str`, `text: str`, and `score: float = 1.0`.
- **`GroundingReport`:** Frozen dataclass with `grounded: bool`, `abstained: bool`, `answer: str`, `cited_chunk_ids: tuple[str, ...]`, `invalid_citations: tuple[str, ...]`, `unsupported_sentences: tuple[str, ...]`, and `reason: str`.
- **`extract_citations(answer: str) -> list[str]`:** Return unique chunk IDs captured by `CITATION_RE` (`[doc_id:idx]`) in order of first appearance.
- **`content_tokens(text: str) -> set[str]`:** Extract lowercase tokens matching `TOKEN_RE`, retaining only tokens not in `STOPWORDS` that either have length `>= 4` or consist solely of digits.
- **`verify_grounded_answer(answer, evidence, *, min_token_overlap=0.65, min_evidence_score=0.0, abstention_text=ABSTENTION_TEXT) -> GroundingReport`:**
  - Raise `ValueError` if `min_token_overlap` is outside `[0.0, 1.0]`.
  - Any failed gate returns `GroundingReport(grounded=False, abstained=True, answer=abstention_text, ...)` in strict priority order:
    1. **`"insufficient_evidence"`:** Blank `answer`, empty `evidence`, or every `chunk.score < min_evidence_score`.
    2. **`"missing_citations"`:** No `[chunk_id]` tags appear anywhere in `answer`.
    3. **`"invalid_citations"`:** One or more cited chunk IDs are absent from `evidence` (`cited_chunk_ids` holds valid IDs, `invalid_citations` holds unknown IDs).
    4. **`"uncited_sentence"` / `"unsupported_claims"`:** Split trimmed `answer` with `SENTENCE_SPLIT_RE`; strip `[...]` tags before computing `content_tokens`. Sentences with non-empty claim tokens fail with `"uncited_sentence"` if they have no `[chunk_id]`, or `"unsupported_claims"` if `|claim_tokens ∩ support_tokens| / |claim_tokens| < min_token_overlap`. `reason` is the failure code of the **first** failing sentence.
  - If all checks pass, return `grounded=True, abstained=False, answer=answer.strip(), reason="verified"`.

## Recommended FDE Reading
- [Citations — Claude Platform Docs](https://platform.claude.com/docs/en/build-with-claude/citations)
- [How does Semantic Caching work?](https://outcomeschool.com/blog/how-does-semantic-caching-work)
