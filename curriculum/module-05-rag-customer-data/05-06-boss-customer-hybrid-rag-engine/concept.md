## Boss Fight: Customer Multi-Tenant Hybrid RAG Engine (with Mini GraphRAG)

Combine every Module 5 pillar into a 4-module offline RAG engine (`chunking.py`, `retrieval.py`, `grounding.py`, `engine.py`).

### FDE Production Framing & Failure Modes
This Boss Fight implements the complete FDE production blueprint—turning raw tenant documents into an **audited open-book system** where retrieval quality bounds generation and every stage enforces strict failure boundaries:
- **Indexing discipline (`chunking.py`):** Deterministic sentence-boundary chunking with overlap and `context_prefix` headers eliminates orphaned pronouns and silent embedding truncation while keeping `doc_id:idx` IDs stable across re-indexing.
- **Pre-retrieval ACL, scale-free fusion & mini GraphRAG (`retrieval.py`):** Filtering `(tenant_id, visibility, allowed_roles)` *before* computing Okapi BM25 (`IDF`/`avgdl`), cosine similarity, RRF (`k = 60`), and tenant-scoped 1-hop entity-link boosting prevents top-K starvation, IDF/rank side-channels, and cross-tenant graph leakage.
- **Groundedness, abstention & outage resilience (`grounding.py`, `engine.py`):** Low-evidence gating (`min_vector_score_when_no_lexical`), strict `[chunk_id]` + per-sentence lexical overlap verification, deterministic extractive fallback (`synthesize_offline_answer`) when `llm_client` is absent or raises, and structured `AuditEvent` logging guarantee safe failure instead of silent hallucination.

### Behavioral Contracts & Invariants

#### 1. `chunking.py`
- **`TextChunk`:** Frozen dataclass with `chunk_id: str`, `doc_id: str`, `index: int`, `text: str`, and `context_prefix: str = ""`.
- **`split_sentences(text: str) -> list[str]`:** Collapse arbitrary whitespace runs into single spaces, return `[]` on blank input, and split on terminal sentence punctuation (`.`, `!`, `?`) followed by whitespace (`SENTENCE_SPLIT_RE`), omitting empty fragments.
- **`chunk_document(doc_id, text, *, max_chars=280, overlap_sentences=1, context_prefix="") -> list[TextChunk]`:**
  - *Validation & empty-text invariant:* Raise `ValueError` if `doc_id` is blank after stripping, `max_chars <= 0`, or `overlap_sentences < 0`. Return `[]` if `text` yields no sentences.
  - *Packing & forward-progress invariant:* Pack consecutive complete sentences within `max_chars`; emit an oversized single sentence intact in its own chunk rather than truncating it. Retain up to `overlap_sentences` trailing sentences for the next chunk while always advancing at least `1` sentence per chunk.
  - *Prefix & ID invariant:* Strip `context_prefix`; when non-empty, store it in `chunk.context_prefix` and prepend it followed by `\n` before the packed body. Assign sequential 0-based `index` and `chunk_id` formatted as `<stripped_doc_id>:<index>`.

#### 2. `retrieval.py`
- **Provided helpers & models:** `Visibility = Literal["public", "internal", "restricted"]`, `VALID_VISIBILITIES`, `tokenize`, `cosine_similarity`, `Embedder` protocol (`embed(text: str) -> Sequence[float]`), `Principal(tenant_id, roles=frozenset())`, `TenantDocument(doc_id, tenant_id, visibility, allowed_roles, text, context_prefix="", entities=frozenset())`, `RetrievalHit(chunk, tenant_id, rrf_score, bm25_score, vector_score, graph_boost=0.0)`.
- **`is_authorized(tenant_id, visibility, allowed_roles, principal) -> bool`:** Fail-closed authorization invariant: deny if `principal.tenant_id` or `tenant_id` is blank after stripping or if they do not match; allow `"public"` within the tenant; require non-empty `principal.roles` (plus role intersection if `allowed_roles` is non-empty) for `"internal"`; require non-empty `allowed_roles` AND role intersection for `"restricted"`; deny any unknown visibility.
- **`MultiTenantHybridIndex(embedder, *, k1=1.5, b=0.75, rrf_k=60)`:**
  - *Parameter invariant:* Validate `k1 > 0.0`, `0.0 <= b <= 1.0`, and `rrf_k >= 1` (`ValueError`).
  - **`add_entity_link(tenant_id: str, entity_a: str, entity_b: str) -> None`:** Register an undirected 1-hop entity link strictly scoped to `tenant_id` (normalizing entities via `.strip().lower()`). Raise `ValueError` if `tenant_id`, `entity_a`, or `entity_b` is blank after stripping.
  - **`ingest_document(doc, *, max_chars=280, overlap_sentences=1) -> list[TextChunk]`:** Reject blank `doc.tenant_id` or invalid `doc.visibility` (`ValueError`), chunk via `chunk_document`, reject duplicate `chunk_id`, embed each `chunk.text` via `embedder.embed`, reject empty embeddings or dimension mismatch (`ValueError`), normalize non-blank `doc.entities` to lowercase, and store the chunk, ACL metadata, entities, and embedding.
  - **`search(principal, query, *, top_k=5, entity_boost=0.02) -> list[RetrievalHit]`:**
    - Validate non-blank `principal.tenant_id`, `top_k >= 1`, and `entity_boost >= 0.0` (`ValueError`).
    - *Pre-retrieval ACL invariant:* Filter indexed entries with `is_authorized` **before** embedding the query, computing Okapi BM25 (`N`, `df`, `avgdl`), scoring cosine similarity, or computing RRF. Return `[]` immediately if no authorized entries exist.
    - Embed `query` and raise `ValueError` on dimension mismatch; compute non-negative Okapi BM25 over unique query tokens (`idf(t) = ln((N - df + 0.5) / (df + 0.5) + 1)`) and cosine similarity exclusively over authorized candidates.
    - *Mini GraphRAG entity-link boost:* Collect normalized query tokens (`set(tokenize(query))`), expand 1-hop entity neighbors using **only** `principal.tenant_id`'s graph links (`expanded = matched_entities | neighbors`), and for any authorized candidate whose normalized `entities` intersect `expanded`, set `graph_boost = entity_boost` and add it to `rrf_score` (otherwise `graph_boost = 0.0`).
    - Assign 1-based `bm25_rank` (`bm25_score > 0.0` only; `0.0` contributes nothing to RRF) and 1-based `vector_rank` (all candidates), fuse via `1 / (rrf_k + rank) + graph_boost`, and return up to `top_k` `RetrievalHit` results ordered by descending `rrf_score`, descending `bm25_score`, descending `vector_score`, and ascending `chunk.chunk_id`.

#### 3. `grounding.py`
- **Provided items:** `ABSTENTION_TEXT`, `CITATION_RE`, `SENTENCE_SPLIT_RE`, `TOKEN_RE`, `STOPWORDS`, `GroundedResponse(answer, citations, grounded, abstained, used_fallback, reason)`, and `content_tokens(text)`.
- **`verify_grounded_response(answer, hits, *, min_token_overlap=0.65) -> tuple[bool, tuple[str, ...], str]`:**
  - Validate `0.0 <= min_token_overlap <= 1.0` (`ValueError`).
  - Evaluate gates in priority order, returning `(False, (), reason)` on the first failure:
    1. `"insufficient_evidence"`: blank `answer` or empty `hits`.
    2. `"missing_citations"`: no `[chunk_id]` tags in `answer`.
    3. `"invalid_citations"`: any cited `chunk_id` is absent from `hits`.
    4. Sentence checks (`SENTENCE_SPLIT_RE`, stripping `[...]` tags via `CITATION_RE` before extracting `content_tokens`, skipping sentences with zero claim tokens): `"uncited_sentence"` if a sentence has no `[chunk_id]` tag, or `"unsupported_claims"` if lexical overlap against the union of `content_tokens` of that sentence's cited chunks is `< min_token_overlap`.
  - Return `(True, tuple(cited_ids_in_first_seen_order), "verified")` when all checks pass.
- **`synthesize_offline_answer(query, hits) -> str`:** Return `ABSTENTION_TEXT` if `hits` is empty. Otherwise, strip any `context_prefix` header line from each hit's text, split body sentences via `split_sentences`, pick the sentence with maximum `content_tokens` overlap against `query` (falling back to the last line of the top hit if none), and insert ` [<chunk_id>]` immediately before its terminal punctuation (`.`, `!`, `?`, defaulting to `.`).

#### 4. `engine.py` (`MultiTenantRagEngine`)
- **Initialization:** `__init__(index, *, llm_client=None, min_token_overlap=0.65, min_vector_score_when_no_lexical=0.15)` initializes `audit_log: list[AuditEvent] = []`.
- **`answer(principal, query, *, top_k=4) -> GroundedResponse`:**
  - *Validation invariant:* Raise `ValueError` if `principal.tenant_id` or `query` is blank after stripping.
  - *Low-evidence abstention invariant:* Retrieve `hits` via `index.search(principal, clean_query, top_k=top_k)`. If `hits` is empty OR `hits[0].bm25_score <= 0.0` while `hits[0].vector_score < min_vector_score_when_no_lexical`, abstain immediately without calling `llm_client` (`grounded=False`, `abstained=True`, `used_fallback=False`, `citations=()`, `answer=ABSTENTION_TEXT`, `reason="insufficient_evidence"`).
  - *LLM generation & verification path (`llm_client is not None`):* Format authorized context as `[<chunk_id>] <chunk.text>` blocks joined by `\n\n` and call `llm_client.generate(query=..., context=..., tenant_id=...)`. If it succeeds, verify via `verify_grounded_response`:
    - On pass: return `GroundedResponse(answer=raw_answer.strip(), citations=cids, grounded=True, abstained=False, used_fallback=False, reason="verified")`.
    - On failure: abstain (`ABSTENTION_TEXT`, `citations=()`, `grounded=False`, `abstained=True`, `used_fallback=False`) propagating the verifier's exact `reason` (`"insufficient_evidence"`, `"missing_citations"`, `"invalid_citations"`, `"uncited_sentence"`, or `"unsupported_claims"`).
  - *Deterministic offline fallback / extractive path (`llm_client is None` OR `llm_client.generate(...)` raises `Exception`):* Synthesize via `synthesize_offline_answer` and verify via `verify_grounded_response`:
    - On pass: return `GroundedResponse` with `grounded=True`, `abstained=False`, `used_fallback=True`, and `reason="offline_fallback"` (when `llm_client` raised) or `reason="offline_extractive"` (when `llm_client is None`).
    - On failure: abstain with `used_fallback=True` and the verifier's `reason`.
  - *Audit trail invariant:* Every non-raising return path from `answer()` must append an `AuditEvent` to `self.audit_log` recording `tenant_id`, normalized `query`, `retrieved_chunk_ids`, `cited_chunk_ids`, `grounded`, `abstained`, `used_fallback`, and `reason`.

## Recommended FDE Reading
- [pgvector README (HNSW, Filtering, Multitenancy & Hybrid Search)](https://github.com/pgvector/pgvector)
- [Citations — Claude Platform Docs](https://platform.claude.com/docs/en/build-with-claude/citations)
- [How does Hybrid Search work?](https://outcomeschool.com/blog/how-does-hybrid-search-work)
- [How do Query Rewriting and Multi-Query Retrieval work?](https://outcomeschool.com/blog/how-do-query-rewriting-and-multi-query-retrieval-work)
- [How does a Reranker work?](https://outcomeschool.com/blog/how-does-a-reranker-work)
