# FDE Reference Notes — module-08

## 1. FDE Customer Framing & Definition of Done
- **Positioning RAG to customers:** Frame RAG as turning a closed-book exam (frozen model weights, zero private data access, confident hallucinations on unseen facts) into an audited open-book workflow. Make explicit that **retrieval bounds generation**—if the right evidence never enters the top-k context window, a larger LLM will still fabricate or hedge.
- **Architecture discipline before complexity:** Ask three gating questions before provisioning a dedicated vector database: (1) Does the whole corpus fit under ~200k tokens (~500 pages)? If yes, stuff the prompt or use prompt caching instead of building a retrieval stack. (2) Are queries structured lookups over dates, amounts, or SKUs? Prefer SQL filtering + BM25. (3) Do documents contain multi-section rules and exceptions (contracts, insurance policies, manuals)? Evaluate tree-based **Vectorless RAG** or small-to-big parent expansion rather than flat fixed-size chunks.
- **Measurable Definition of Done (DoD):**
  - **Retrieval recall & precision:** Measure hit-rate / top-k recall against a golden set of >=20 real user questions per document archetype before tuning prompts; verify multi-aspect and negation queries retrieve both rules and exceptions.
  - **Tenant & ACL isolation:** Zero cross-tenant leakage across lexical (BM25), dense, hybrid fusion (RRF), reranked outputs, and any semantic cache layer (enforced **pre-retrieval** via tenant/role filters, never post-retrieval trimming).
  - **Groundedness & safe abstention:** Every factual claim maps to verified `[doc_id:idx]` chunk citations; ungrounded or ambiguous queries trigger explicit abstention instead of extrapolation.
  - **Latency & cost budget:** Explicit p95 budget across optional query rewriting, first-stage hybrid retrieval (ms), optional cross-encoder reranking of a bounded shortlist (100–200 -> top 5–10), and generation tokens.

## 2. Production Mechanisms, Failure Modes & Trade-Offs
- **Chunking Engineering & Sizing Rules:**
  - *Failure mode of naive fixed slicing:* Cuts sentences, tables, code blocks, and conditional clauses mid-thought; leaves pronoun-heavy fragments ("this limit", "the company") detached from entities, silently killing both dense and lexical recall.
  - *Practical hierarchy:* Clean PDF headers/footers/page numbers first; split by document headings (`#`/`##`/HTML tags) and prepend the heading path (`Doc > Section`); split oversized sections recursively (`["\n\n", "\n", ". ", " "]`) with **10–20% overlap** (e.g., 50–100 tokens on 500-token chunks) while keeping tables/code intact.
  - *Granularity & limits:* Match chunk size to answer shape—200–300 tokens (FAQs), 500–800 tokens (procedural/policy default), 1000–1500 tokens + **small-to-big** (index sharp child chunks, deduplicate and pass full parent section to LLM). Never exceed the embedding model's max token limit (silent truncation drops tail facts). Any change to chunk size, overlap, or embedding model invalidates the entire index and forces full re-indexing.
  - *When NOT to use semantic/agentic chunking:* Semantic chunking (sentence-to-sentence cosine drops) is slow, threshold-sensitive, and fails on uniform prose; agentic LLM chunking is non-deterministic and too costly for scale—reserve it for small sets of complex messy tables/contracts.
- **Okapi BM25 & Lexical Retrieval:**
  - *Mechanism:* Term score `IDF(t) * (f * (k1 + 1)) / (f + k1 * (1 - b + b * |D| / avgdl))` with `IDF(t) = ln((N - n + 0.5)/(n + 0.5) + 1)`. Solves common-word dominance (IDF), keyword stuffing via saturation (`k1 ≈ 1.2`, cap `k1 + 1`), and unfair long-doc bias via length normalization (`b ≈ 0.75`). Inverted index gives fast posting-list lookup with zero GPU/training.
  - *Failure modes:* Blind to synonyms ("return" vs "send back"), word order, and negation ("not covered"). Essential complement for exact SKUs (`SKU-48217`), error codes (`ERR_500`), invoice IDs, and clause numbers (`14.2.b`).
- **Hybrid Search & Rank Fusion (RRF vs Normalized Blend):**
  - *Never sum raw scores:* BM25 is unbounded (`[0, ∞)`) while cosine similarity sits in `[0, 1]`; direct addition lets BM25 crush dense signals.
  - *Reciprocal Rank Fusion (RRF):* `score(d) = sum_i 1 / (k + rank_i(d))` (typically `k = 60`). Scale-free, tuning-free default that promotes consensus chunks appearing near the top of both lexical and dense lists. Use min-max normalized weighted sums only when domain telemetry justifies explicit skew (e.g., `0.7` lexical / `0.3` semantic for code-heavy corpora).
- **Contextual Retrieval:**
  - *Mechanism:* At index time, prepend a 50–100 token situating note (via cheap LLM + prompt caching over `<document>`, ~$1.02/1M doc tokens with small models like Haiku, or zero-cost metadata path headers) before creating *both* embeddings and BM25 postings. Zero query-time latency penalty.
  - *Impact & limits:* Reported top-20 retrieval failure rates drop from **5.7%** (dense baseline) -> **3.7%** (-35%, Contextual Embeddings) -> **2.9%** (-49%, + Contextual BM25) -> **1.9%** (-67%, + Reranking). Skip for self-contained FAQs or `<200k`-token corpora; monitor for LLM-hallucinated context notes during ingestion.
- **Two-Stage Retrieval, Rerankers & Late Interaction:**
  - *Bi-encoder vs Cross-encoder:* Bi-encoders encode query and doc independently (precomputable, ANN-fast, loses fine token interaction and negation nuance). Cross-encoders attend across `[query; doc]` jointly (high precision, O(N) inference—prohibitive on full corpus).
  - *Budget:* Retrieve 100–200 candidates via fast Stage-1 (hybrid BM25+dense) -> cross-encoder rerank (e.g., self-hosted BGE reranker) -> pass top 5–10 chunks to LLM (keeping prompt compact to avoid lost-in-the-middle).
  - *ColBERT (Late Interaction):* Stores per-token embeddings at index time and performs late token-level MaxSim at query time—more precise than bi-encoders, faster than cross-encoders, but requires much larger vector storage if pre-encoded across the whole corpus.
- **Query Rewriting, Multi-Query (RAG-Fusion) & Semantic Caching:**
  - *Query-side transforms:* Standalone conversational rewrite fixes coreference ("And what about Basic?"); step-back rewriting surfaces background rules; Multi-Query (`n ≈ 3` angles + original query merged via RRF `k=60`) boosts recall on multi-part questions ("compare A and B"). Adds pre-search LLM latency/cost and risks entity/version drift—skip on crisp single-fact queries and pair Multi-Query with reranking to prune noisy tail chunks.
  - *Semantic Caching:* Caches `(query_embedding, answer)` and returns on `cosine >= threshold` (typically `0.85–0.95`), bypassing LLM generation (unlike prompt caching, which only reuses KV prefixes). **Failure modes:** Low thresholds (`0.50`) cause catastrophic cross-entity collisions ("capital of France" -> Germany); unsuitable for time-varying queries; in multi-tenant RAG, **must be partitioned by tenant/ACL scope** or it becomes a cross-tenant data-leak vector.
- **Vectorless RAG (Tree/Reasoning Retrieval):**
  - *Mechanism:* Keeps structured docs intact as a hierarchical ToC tree (title + 1–2 line summary + page/section pointer). LLM walks top-down level by level with explicit reasoning traces, then reads full unchunked sections.
  - *Trade-offs:* Eliminates chunk boundary splits, embedding/vector-DB ops, re-indexing on edits, and blind negation/code failures (pulls both coverage in Ch. 3 and waiting-period exceptions in Ch. 5). Slower and costlier per query (multiple LLM hops), fails on unstructured logs/chats without headings, and needs a fast pre-filter (BM25/vector) above ~thousands of docs.

## 3. Stage-by-Stage Enrichment Map
- **`08-01` (Briefing):** Frame RAG's two-phase split (indexing vs query), why retrieval quality bounds generation, why BM25+dense+RRF beats single-mode search, why pre-retrieval ACL prevents cross-tenant leakage in ranking/IDF/caches, and when `<200k`-token stuffing or Vectorless tree-search beats a vector DB.
- **`08-02` (Chunking, BM25 & RRF Hybrid Index):** Reinforce deterministic sentence/heading-aware chunking with 10–20% overlap (`doc_id:idx`), contextual metadata headers, Okapi BM25 (`k1=1.2`, `b=0.75`, IDF smoothing) exact-match intuition, why raw BM25 + cosine scores cannot be summed directly, and RRF (`k=60`) scale-free fusion.
- **`08-03` (Pre-Retrieval ACL Isolation):** Highlight why post-retrieval filtering leaks via ranking/IDF/cache side-channels; enforce `(tenant, role, visibility)` predicates inside first-stage lexical/dense/semantic-cache lookups before scoring or context assembly.
- **`08-04` (Verified Citations & Abstention):** Connect chunk context preservation and negation/exception sensitivity to strict `[doc_id:idx]` citation checks, lexical grounding verification, and safe abstention when retrieved evidence lacks direct support.
- **`08-05` (Trade-Off Quiz):** Contrast PostgreSQL (`pgvector` + FTS) vs dedicated Vector DB, Vector RAG vs Vectorless tree search (structured rule+exception docs vs millions of short articles), chunk sizing (`200–300` vs `500–800` vs small-to-big), and bi-encoder + RRF vs cross-encoder reranking (`100–200 -> 5–10`) vs ColBERT storage trade-offs.
- **`08-06` (Write the Test):** Target regression & mutation cases for cross-tenant leakage (lexical, vector, RRF, and semantic-cache boundaries), hallucinated `[doc_id:idx]` citations, negation/exception misses, and abstention enforcement.
- **`08-07` (Boss: Multi-Tenant Grounded RAG Engine):** Synthesize end-to-end deterministic chunking + contextual headers, pre-retrieval ACL-filtered BM25+RRF hybrid retrieval, optional shortlist reranking, verified `[doc_id:idx]` citations, and safe offline fallback.

## 4. Verified Reading Links
- [How does RAG work?](https://outcomeschool.com/blog/retrieval-augmented-generation-rag)
- [How does BM25 work?](https://outcomeschool.com/blog/bm25)
- [How does Hybrid Search work?](https://outcomeschool.com/blog/how-does-hybrid-search-work)
- [How does a Reranker work?](https://outcomeschool.com/blog/how-does-a-reranker-work)
- [How to Chunk Documents for RAG? Chunking Strategies Explained](https://outcomeschool.com/blog/chunking-strategies-for-rag)
- [How does Contextual Retrieval work?](https://outcomeschool.com/blog/how-does-contextual-retrieval-work)
- [How do Query Rewriting and Multi-Query Retrieval work?](https://outcomeschool.com/blog/how-do-query-rewriting-and-multi-query-retrieval-work)
- [How does Semantic Caching work?](https://outcomeschool.com/blog/how-does-semantic-caching-work)
- [What is Vectorless RAG? RAG Without Embeddings or a Vector Database](https://outcomeschool.com/blog/vectorless-rag)

## Primary Official Sources (Verified)
- **Anthropic — Contextual Retrieval (`HTTP 200`, canonical after `308` from `news/contextual-retrieval` and `engineering/contextual-retrieval`):** [Contextual retrieval in AI systems](https://www.anthropic.com/research/contextual-retrieval)
  - *Key engineering points:* Prepends short chunk-specific document context before computing both embeddings (*Contextual Embeddings*) and lexical postings (*Contextual BM25*), cutting failed retrievals by **49%** (and **67%** when paired with reranking); recommends prompting directly over a full knowledge base when it fits under ~200k tokens.
  - *Stage mapping:* `08-01` (prompt stuffing `<200k` tokens vs RAG), `08-02` (chunk context preservation + Contextual BM25/dense indexing), `08-05` (shortlist reranking trade-offs), `08-07` (contextual headers in hybrid engine).
- **Anthropic — Prompt Caching (`HTTP 200`):** [Prompt caching — Claude Platform Docs](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
  - *Key engineering points:* Reuses repetitive prompt prefixes (system instructions or shared source documents) across calls to lower latency and token cost, enabling both `<200k`-token corpus stuffing and affordable batch Contextual Retrieval ingestion.
  - *Stage mapping:* `08-01` (prompt caching vs retrieval stack gating), `08-05` (cost/latency comparison vs semantic caching).
- **Anthropic — Citations (`HTTP 200`):** [Citations — Claude Platform Docs](https://platform.claude.com/docs/en/build-with-claude/citations)
  - *Key engineering points:* Grounds model outputs in provided source documents (plain text, PDFs, or custom content blocks) with structured citation spans so claims trace back to verified evidence.
  - *Stage mapping:* `08-04` (verified `[doc_id:idx]` citations & grounding), `08-06` (regression tests for hallucinated citations and abstention), `08-07` (end-to-end grounded response contract).
- **PostgreSQL Official Docs — Full Text Search Overview (`HTTP 200`):** [Chapter 12. Full Text Search](https://www.postgresql.org/docs/current/textsearch.html)
  - *Key engineering points:* Covers PostgreSQL native text search architecture—`tsvector` document representation, `tsquery` matching (`@@`), linguistic dictionaries/stemming, ranking, and index support.
  - *Stage mapping:* `08-01` (SQL + FTS baseline), `08-02` (lexical matching & normalization), `08-05` (Postgres FTS vs dedicated search engines).
- **PostgreSQL Official Docs — Text Search Controls & Index Types (`HTTP 200`):** [12.3. Controlling Text Search](https://www.postgresql.org/docs/current/textsearch-controls.html) and [12.9. Preferred Index Types for Text Search](https://www.postgresql.org/docs/current/textsearch-indexes.html)
  - *Key engineering points:* Documents `to_tsvector`, `plainto_tsquery`, `ts_rank` / `ts_rank_cd`, highlighting, and GIN vs GiST index trade-offs for accelerating full-text queries.
  - *Stage mapping:* `08-02` (lexical scoring & GIN indexing), `08-05` (index choice and latency/update trade-offs).
- **PostgreSQL Official Docs — Row Security Policies (`HTTP 200`):** [5.10. Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
  - *Key engineering points:* Enforces per-user/per-tenant row visibility inside SQL via `ENABLE ROW LEVEL SECURITY` (default-deny when enabled without policies) and `CREATE POLICY`, while noting `BYPASSRLS` and table-owner caveats.
  - *Stage mapping:* `08-03` (pre-retrieval tenant/ACL isolation), `08-06` (cross-tenant isolation tests), `08-07` (multi-tenant RAG enforcement).
- **pgvector Official Repository (`HTTP 200`):** [pgvector README (HNSW, Filtering, Multitenancy & Hybrid Search)](https://github.com/pgvector/pgvector)
  - *Key engineering points:* Covers `vector`/`halfvec`/`bit`/`sparsevec` types, distance operators (`<->`, `<#>`, `<=>`), HNSW build/search tuning (`m = 16`, `ef_construction = 64`, `hnsw.ef_search = 40`), why approximate HNSW filtering applies *after* graph scan (`hnsw.iterative_scan = strict_order | relaxed_order`, `hnsw.max_scan_tuples`), `PARTITION BY LIST` for tenant isolation, and Hybrid Search pairing `pgvector` with Postgres FTS + RRF or a cross-encoder.
  - *Stage mapping:* `08-02` (hybrid dense + FTS + RRF), `08-03` (filtered ANN recall traps & multi-tenant partitioning), `08-05` (`pgvector` HNSW vs dedicated vector DB, iterative scans vs cross-encoder reranking), `08-07` (production hybrid multi-tenant engine).

