## Pre-Retrieval Multi-Tenant ACL Isolation, Multi-Query Retrieval & Reranking

In enterprise multi-tenant RAG, **zero cross-tenant leakage** is a non-negotiable Definition of Done requirement. Filtering permissions **after** `top_k` hybrid search breaks both security and recall:
1. **Top-K Starvation:** Another tenant's matching chunks fill `top_k`, leaving the caller with `0` results after post-filtering.
2. **Statistical Side-Channel Leakage:** Global BM25 `df` (IDF), `avgdl`, and rank positions shift when another tenant adds or removes confidential documents.
3. **Multi-Query & Reranker Bleed:** Query rewriting / Multi-Query (RAG-Fusion) expands recall by running multiple query variants and fusing them with RRF, while a Stage-2 cross-encoder reranker scores `[query; chunk]` jointly over a bounded shortlist. Both layers **must** operate strictly inside the pre-filtered `(tenant_id, roles, visibility)` boundary.

### Behavioral Contracts & Invariants (`acl_retriever.py`)
- **`Visibility`:** `Literal["public", "internal", "restricted"]`
- **`Principal`:** Frozen dataclass with `tenant_id: str` and `roles: frozenset[str] = field(default_factory=frozenset)`.
- **`AclDocumentChunk`:** Frozen dataclass with `chunk_id: str`, `doc_id: str`, `tenant_id: str`, `visibility: Visibility`, `allowed_roles: frozenset[str]`, `text: str`, and `embedding: tuple[float, ...]`.
- **`AclRetrievalResult`:** Frozen dataclass with `chunk: AclDocumentChunk`, `rrf_score: float`, `bm25_score: float`, `vector_score: float`, and `rerank_score: float | None = None`.
- **`Reranker` (`Protocol`):** Defines `score(self, query: str, text: str) -> float`.

#### 1. Fail-Closed Authorization Invariant (`is_chunk_authorized(chunk, principal) -> bool`)
1. **Hard Tenant Wall:** Return `False` if either `principal.tenant_id` or `chunk.tenant_id` is blank after stripping, or if `chunk.tenant_id != principal.tenant_id`.
2. **`"public"`:** Authorized for any principal belonging to the same tenant.
3. **`"internal"`:** Requires `principal.roles` to be non-empty; if `chunk.allowed_roles` is non-empty, the principal must share at least one role with `chunk.allowed_roles`.
4. **`"restricted"`:** Requires `chunk.allowed_roles` to be non-empty AND `principal.roles` to share at least one role with `chunk.allowed_roles`.
5. **Unknown visibility:** Any unexpected visibility value returns `False`.

#### 2. Tenant-Isolated Hybrid Search (`MultiTenantRetriever`)
- **`add_chunks(chunks)`:** Validate the entire batch atomically before mutating state (`ValueError` on blank `tenant_id`, invalid `visibility`, empty embedding, embedding dimension mismatch, or duplicate `chunk_id`).
- **`authorized_chunks(principal) -> list[AclDocumentChunk]`:** Return all stored chunks passing `is_chunk_authorized(chunk, principal)`.
- **`search(principal, query, query_embedding, *, top_k=5) -> list[AclRetrievalResult]`:**
  - Raise `ValueError` if `principal.tenant_id` is blank, `top_k < 1`, or `query_embedding` dimension mismatches a non-empty corpus.
  - Restrict candidates via `authorized_chunks(principal)` **before** computing BM25 (`N`, `df`, `avgdl` over unique query tokens), cosine similarity, or 1-based RRF ranks (`bm25_rank` only for `bm25_score > 0.0`; `vector_rank` over all authorized candidates).
  - Sort by `(-rrf_score, -bm25_score, -vector_score, chunk.chunk_id)` and return `[:top_k]`.
- **`multi_query_search(principal, query_variants, *, per_query_k=5, top_k=5) -> list[AclRetrievalResult]`:**
  - `query_variants` is a `Sequence[tuple[str, Sequence[float]]]` of `(rewritten_query, embedding)` pairs.
  - Raise `ValueError` if `query_variants` is empty, `per_query_k < 1`, `top_k < 1`, or `principal.tenant_id` is blank.
  - Run `self.search(principal, q_text, q_emb, top_k=per_query_k)` for each variant (preserving strict pre-retrieval ACL isolation), fuse variant ranks via `1 / (self.rrf_k + rank)` (1-based rank within each variant), track the max `bm25_score` and max `vector_score` per `chunk_id`, and return up to `top_k` sorted by `(-rrf_score, -bm25_score, -vector_score, chunk.chunk_id)`.
- **`rerank(query, candidates, reranker, *, top_k=5) -> list[AclRetrievalResult]`:**
  - Raise `ValueError` if `top_k < 1`. Return `[]` if `candidates` is empty.
  - Score each candidate with `reranker.score(query, res.chunk.text)`, return updated `AclRetrievalResult` instances with `rerank_score` set, sorted by `(-rerank_score, -rrf_score, chunk.chunk_id)`, sliced to `[:top_k]`.
- **`build_context_window(results, *, max_chars=1200) -> str`:**
  - Raise `ValueError` if `max_chars <= 0`. Format `[<chunk_id>] <text>` separated by `\n\n` within `max_chars` (truncating the first entry to `max_chars` if it alone exceeds `max_chars`).

## Recommended FDE Reading
- [5.10. Row Security Policies — PostgreSQL Docs](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
- [pgvector README (HNSW, Filtering, Multitenancy & Hybrid Search)](https://github.com/pgvector/pgvector)
- [How do Query Rewriting and Multi-Query Retrieval work?](https://outcomeschool.com/blog/how-do-query-rewriting-and-multi-query-retrieval-work)
- [How does a Reranker work?](https://outcomeschool.com/blog/how-does-a-reranker-work)
