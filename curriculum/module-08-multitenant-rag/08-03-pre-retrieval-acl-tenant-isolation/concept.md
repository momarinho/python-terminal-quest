## Pre-Retrieval Multi-Tenant ACL Isolation

Filtering permissions **after** `top_k` hybrid search breaks both security and recall:
1. **Top-K Starvation:** Another tenant's matching chunks fill `top_k`, leaving the caller with `0` results after post-filtering.
2. **Statistical Side-Channel Leakage:** Global BM25 `df` (IDF), `avgdl`, and rank positions change when another tenant adds or removes confidential documents.

### Exact Contracts (`acl_retriever.py`)
- **`Visibility`:** `Literal["public", "internal", "restricted"]`
- **`Principal`:** Frozen dataclass with `tenant_id: str` and `roles: frozenset[str] = field(default_factory=frozenset)`.
- **`AclDocumentChunk`:** Frozen dataclass with `chunk_id: str`, `doc_id: str`, `tenant_id: str`, `visibility: Visibility`, `allowed_roles: frozenset[str]`, `text: str`, and `embedding: tuple[float, ...]`.
- **`AclRetrievalResult`:** Frozen dataclass with `chunk: AclDocumentChunk`, `rrf_score: float`, `bm25_score: float`, and `vector_score: float`.

#### Fail-Closed Authorization (`is_chunk_authorized(chunk, principal) -> bool`)
1. **Hard Tenant Wall:** Return `False` if `principal.tenant_id.strip()` or `chunk.tenant_id.strip()` is empty, or if `chunk.tenant_id != principal.tenant_id`.
2. **`"public"`:** Authorized for any principal within the same `tenant_id`.
3. **`"internal"`:** Requires at least one role (`bool(principal.roles)`), and if `chunk.allowed_roles` is non-empty, requires `bool(principal.roles & chunk.allowed_roles)`.
4. **`"restricted"`:** Requires non-empty `chunk.allowed_roles` AND `bool(principal.roles & chunk.allowed_roles)` (empty `allowed_roles` denies everyone).

#### Tenant-Isolated Hybrid Search (`MultiTenantRetriever`)
- **`add_chunks(chunks)`:** Reject duplicate `chunk_id`, blank `tenant_id`, invalid `visibility`, empty embeddings, or dimension mismatch (`ValueError`).
- **`authorized_chunks(principal) -> list[AclDocumentChunk]`:** Return all chunks passing `is_chunk_authorized`.
- **`search(principal, query, query_embedding, *, top_k=5) -> list[AclRetrievalResult]`:**
  - Validate non-blank `principal.tenant_id`, `top_k >= 1`, and matching `query_embedding` dimension when corpus is non-empty (`ValueError`).
  - **Pre-filter first:** Restrict candidates via `authorized_chunks(principal)` **before** computing BM25 (`N = len(candidates)`, `df`, `avgdl`, `idf(t) = math.log((N - df + 0.5) / (df + 0.5) + 1.0)`), cosine similarity, and RRF (`1 / (rrf_k + rank)`).
  - Return up to `top_k` sorted by `(-rrf_score, -bm25_score, -vector_score, chunk.chunk_id)`.
- **`build_context_window(results, *, max_chars=1200) -> str`:** Validate `max_chars > 0` (`ValueError`), format entries as `f"[{r.chunk.chunk_id}] {r.chunk.text}"` joined by `"\n\n"`, stopping before exceeding `max_chars` (if the first entry alone exceeds `max_chars`, slice it to `max_chars`).
