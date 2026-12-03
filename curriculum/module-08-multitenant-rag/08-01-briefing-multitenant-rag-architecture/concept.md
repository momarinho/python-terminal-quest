## Briefing: Multi-Tenant Grounded RAG Architecture

Production RAG fails in three recurring ways: **naive chunking** destroys context, **single-mode retrieval** misses exact identifiers or synonyms, and **post-retrieval ACL filtering** silently leaks cross-tenant metadata while starving authorized recall.

### 1. Contextual Retrieval & Deterministic Chunking
- Fixed character slicing cuts mid-sentence and strips pronouns from their subjects. Splitting on sentence boundaries with deterministic overlap preserves local coherence and produces stable, addressable IDs (`doc_id:idx`).
- **Contextual Retrieval** prepends a compact document or section header (for example, `"Tenant Acme | Security Policy > API Keys"`) to each chunk before lexical and vector indexing, ensuring isolated chunks remain interpretable during retrieval.

### 2. Hybrid Retrieval: Okapi BM25 + Vectors + RRF
- **Okapi BM25** excels at exact tokens (`HTTP_429`, `selectinload`, `INV-2048`), applying term-frequency saturation (`k1`) and document-length normalization (`b`).
- **Dense cosine similarity** captures semantic paraphrases where exact words differ.
- Because BM25 scores are unbounded while cosine scores sit in `[-1, 1]`, adding raw scores is fragile. **Reciprocal Rank Fusion (RRF)** merges ranked lists using rank positions:
  `score(d) = sum(1 / (k + rank_i(d)))` (commonly `k = 60`).

### 3. Why Pre-Retrieval ACL Isolation Is Mandatory
Never run top-K retrieval across all tenants and filter afterward:
1. **Top-K Starvation:** Another tenant's high-scoring documents can fill all `top_k` slots, leaving the authorized caller with empty context despite valid documents existing.
2. **IDF & Rank Side-Channels:** Global document frequencies (`df`) and rank positions shift depending on another tenant's private corpus.
Filter strictly by `(tenant_id, roles, visibility)` **before** computing BM25 statistics, vector rankings, or context assembly.

### 4. Verified Grounding & Safe Abstention
A grounded answer must prove its provenance:
- Every cited `[doc_id:idx]` tag must exist in the authorized retrieved evidence for that request.
- Every factual sentence must maintain lexical overlap with its cited chunks.
- When authorized evidence is absent, citations are fabricated, or claims lack support, the engine must **abstain** rather than guess.
