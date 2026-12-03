## Boss Fight: Multi-Tenant Grounded RAG Engine

Combine every Module 8 pillar into a 4-module offline RAG engine (`chunking.py`, `retrieval.py`, `grounding.py`, `engine.py`).

### Exact Architecture & Contracts
1. **`chunking.py`:**
   - `TextChunk(chunk_id, doc_id, index, text, context_prefix="")` (frozen dataclass).
   - `split_sentences(text) -> list[str]` and `chunk_document(doc_id, text, *, max_chars=280, overlap_sentences=1, context_prefix="") -> list[TextChunk]`: deterministic sentence-boundary overlapping chunking with `doc_id:idx` IDs and optional `context_prefix\n` header.
2. **`retrieval.py`:**
   - `Principal(tenant_id, roles=frozenset())`, `TenantDocument(doc_id, tenant_id, visibility, allowed_roles, text, context_prefix="")`, `RetrievalHit(chunk, tenant_id, rrf_score, bm25_score, vector_score)`, and `Embedder` protocol (`embed(text: str) -> Sequence[float]`).
   - `is_authorized(tenant_id, visibility, allowed_roles, principal) -> bool`: fail-closed tenant + `public`/`internal`/`restricted` RBAC checks.
   - `MultiTenantHybridIndex(embedder, *, k1=1.5, b=0.75, rrf_k=60)`:
     - `ingest_document(doc, *, max_chars=280, overlap_sentences=1) -> list[TextChunk]` chunks and embeds the document (rejecting duplicate `chunk_id`, blank `tenant_id`, or invalid `visibility`).
     - `search(principal, query, *, top_k=5) -> list[RetrievalHit]` applies **pre-retrieval ACL filtering** before computing Okapi BM25 (`idf = log((N - df + 0.5)/(df + 0.5) + 1)`), cosine similarity, and RRF (`1/(rrf_k + rank)`).
3. **`grounding.py`:**
   - `GroundedResponse(answer, citations, grounded, abstained, used_fallback, reason)` and `ABSTENTION_TEXT`.
   - `verify_grounded_response(answer, hits, *, min_token_overlap=0.65) -> tuple[bool, tuple[str, ...], str]`: validates citations and per-sentence lexical grounding, returning `(ok, citations, reason)` with exact `reason` strings:
     - `"insufficient_evidence"`: `answer.strip()` is blank or `hits` is empty.
     - `"missing_citations"`: no `[chunk_id]` citation tags appear in the answer.
     - `"invalid_citations"`: any cited `chunk_id` is absent from `hits`.
     - `"uncited_sentence"`: a sentence with non-empty `content_tokens` has no `[chunk_id]` citation.
     - `"unsupported_claims"`: a cited sentence's content-token overlap ratio against its cited chunks is `< min_token_overlap`.
     - `"verified"`: all sentences and citations pass verification.
   - `synthesize_offline_answer(query, hits) -> str`: selects the highest-overlap body sentence from `hits` and appends ` [{hit.chunk.chunk_id}]` before its terminal punctuation (e.g. `"... [doc:0]."`).
4. **`engine.py` (`MultiTenantRagEngine`):**
   - `__init__(index, *, llm_client=None, min_token_overlap=0.65, min_vector_score_when_no_lexical=0.15)` with `audit_log: list[AuditEvent]`.
   - `answer(principal, query, *, top_k=4) -> GroundedResponse`:
     - Validates non-blank `principal.tenant_id` and `query` (`ValueError`).
     - Abstains (`reason="insufficient_evidence"`, `used_fallback=False`) when `hits` is empty or `hits[0].bm25_score <= 0.0 and hits[0].vector_score < min_vector_score_when_no_lexical`.
     - If `llm_client` succeeds, verifies output via `verify_grounded_response`: returns `grounded=True, used_fallback=False, reason="verified"` on success, or abstains (`ABSTENTION_TEXT`, `used_fallback=False`) propagating the exact failure `reason` (`"insufficient_evidence"`, `"missing_citations"`, `"invalid_citations"`, `"uncited_sentence"`, or `"unsupported_claims"`).
     - If `llm_client is None` or `llm_client.generate(...)` raises an exception, falls back cleanly to `synthesize_offline_answer` and verifies it: on success returns `used_fallback=True, grounded=True` with `reason="offline_fallback"` when `llm_client` raised an exception, or `reason="offline_extractive"` when `llm_client is None` (if verification fails, abstains with `used_fallback=True` and the verifier's `reason`).
     - Always appends an `AuditEvent` to `self.audit_log`.
