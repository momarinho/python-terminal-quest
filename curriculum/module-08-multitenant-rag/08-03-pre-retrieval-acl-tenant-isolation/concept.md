## Pre-Retrieval Multi-Tenant ACL Isolation

In enterprise multi-tenant RAG, **zero cross-tenant leakage** is a non-negotiable Definition of Done requirement. Filtering permissions **after** `top_k` hybrid search breaks both security and recall:
1. **Top-K Starvation:** Another tenant's matching chunks fill `top_k`, leaving the caller with `0` results after post-filtering.
2. **Statistical Side-Channel Leakage:** Global BM25 `df` (IDF), `avgdl`, and rank positions shift when another tenant adds or removes confidential documents.
3. **Production Cache & Reranker Bleed:** In production architectures that add a semantic cache (`cosine >= 0.85–0.95`) or a second-stage cross-encoder reranker, both layers **must also operate strictly inside `(tenant_id, roles, visibility)` boundaries**. An unpartitioned semantic cache—or a loose similarity threshold like `0.50`—turns cached answers into a cross-tenant data-leak vector.

By enforcing fail-closed ACL predicates **before** Stage-1 lexical/dense scoring, unauthorized documents never consume retrieval budget, never skew IDF/RRF statistics, and never enter rerankers or LLM context windows. Tight `max_chars` context assembly also prevents prompt bloat and lost-in-the-middle distraction while keeping `[chunk_id]` tags verifiable.

### Behavioral Contracts & Invariants (`acl_retriever.py`)
- **`Visibility`:** `Literal["public", "internal", "restricted"]`
- **`Principal`:** Frozen dataclass with `tenant_id: str` and `roles: frozenset[str] = field(default_factory=frozenset)`.
- **`AclDocumentChunk`:** Frozen dataclass with `chunk_id: str`, `doc_id: str`, `tenant_id: str`, `visibility: Visibility`, `allowed_roles: frozenset[str]`, `text: str`, and `embedding: tuple[float, ...]`.
- **`AclRetrievalResult`:** Frozen dataclass with `chunk: AclDocumentChunk`, `rrf_score: float`, `bm25_score: float`, and `vector_score: float`.

#### Fail-Closed Authorization Invariant (`is_chunk_authorized(chunk, principal) -> bool`)
Authorization must fail closed whenever identity, tenant, visibility, or role requirements are unmet:
1. **Hard Tenant Wall:** Deny (`False`) if either `principal.tenant_id` or `chunk.tenant_id` is blank after stripping, or if `chunk.tenant_id` does not exactly match `principal.tenant_id`.
2. **`"public"`:** Authorized for any principal belonging to the same tenant.
3. **`"internal"`:** Requires the principal to hold at least one role; additionally, if `chunk.allowed_roles` is non-empty, the principal must share at least one role with `chunk.allowed_roles`.
4. **`"restricted"`:** Requires `chunk.allowed_roles` to be non-empty AND the principal to share at least one role with `chunk.allowed_roles` (empty `allowed_roles` denies everyone).
5. **Unknown visibility:** Any unexpected visibility value denies (`False`).

#### Tenant-Isolated Hybrid Search (`MultiTenantRetriever`)
- **`add_chunks(chunks)`:**
  - *Batch atomicity invariant:* Validate every chunk in the incoming sequence **before** mutating internal index state; if any item raises `ValueError`, zero chunks from that batch are stored and any previously unset embedding dimension remains unset.
  - *Validation rules (`ValueError`):* Reject blank `tenant_id`, visibility outside `VALID_VISIBILITIES` (`"public"`, `"internal"`, `"restricted"`), empty embeddings, embedding dimension mismatch (within the batch or against already-indexed chunks), or duplicate `chunk_id` (within the batch or against already-indexed chunks).
- **`authorized_chunks(principal) -> list[AclDocumentChunk]`:** Return all stored chunks passing `is_chunk_authorized(chunk, principal)`.
- **`search(principal, query, query_embedding, *, top_k=5) -> list[AclRetrievalResult]`:**
  - *Input validation invariant:* Raise `ValueError` if `principal.tenant_id` is blank after stripping, `top_k < 1`, or `query_embedding` dimension mismatches a non-empty corpus.
  - *Pre-retrieval isolation invariant:* Restrict candidates via `authorized_chunks(principal)` **before** computing BM25 statistics (`N`, `df`, `avgdl`), cosine similarity, or RRF ranks. Return `[]` immediately if no authorized candidates exist.
  - *Scoped BM25 invariant:* Tokenize chunks and query via `tokenize(text)`, deduplicate repeated query terms (preserving unique terms rather than summing duplicates), and compute non-negative Okapi BM25 over the authorized candidate set (`N = len(candidates)`, `idf(t) = ln((N - df + 0.5) / (df + 0.5) + 1)`, returning `0.0` if chunk length or `avgdl` is `0`).
  - *1-based RRF & zero-score participation invariant:*
    - Rank **only** candidates with `bm25_score > 0.0` (descending `bm25_score`, tie-broken by ascending `chunk.chunk_id`) for 1-based `bm25_rank`; candidates with `bm25_score == 0.0` receive no BM25 rank and contribute `0.0` to the BM25 RRF term.
    - Rank **all** authorized candidates (including zero or negative cosine scores, descending `vector_score`, tie-broken by ascending `chunk.chunk_id`) for 1-based `vector_rank`.
    - Fuse via `1 / (rrf_k + rank)` across present ranks, returning up to `top_k` results sorted by descending `rrf_score`, descending `bm25_score`, descending `vector_score`, and ascending `chunk.chunk_id`.
- **`build_context_window(results, *, max_chars=1200) -> str`:**
  - Validate `max_chars > 0` (`ValueError`).
  - Format entries as `[<chunk_id>] <text>` separated by blank lines (`\n\n`), accumulating in order without exceeding `max_chars`; if the very first entry alone exceeds `max_chars`, truncate that single entry to `max_chars`.

## Recommended FDE Reading
- [5.10. Row Security Policies — PostgreSQL Docs](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
- [pgvector README (HNSW, Filtering, Multitenancy & Hybrid Search)](https://github.com/pgvector/pgvector)
- [How does Semantic Caching work?](https://outcomeschool.com/blog/how-does-semantic-caching-work)
