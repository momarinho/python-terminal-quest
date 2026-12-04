## Briefing: Multi-Tenant Grounded RAG Architecture

In FDE engagements, frame RAG to customers as turning a **closed-book exam** (frozen model weights, zero private data access, confident hallucinations on unseen facts) into an **audited open-book workflow**. Production RAG splits cleanly into two phases—**indexing** (clean, chunk, situate, embed/post) and **query** (ACL filter, hybrid retrieval, optional reranking, grounded generation)—and follows one governing law: **retrieval bounds generation**. If the right evidence never enters the top-K context window, a larger LLM will still fabricate or hedge.

### 0. Architecture Discipline Before Complexity
Before provisioning a dedicated vector database, pass three gating checks:
1. **Small-corpus gate (`<200k` tokens / ~500 pages):** Stuff the prompt or use prompt caching instead of building a retrieval stack.
2. **Structured lookup gate (dates, amounts, SKUs):** Prefer SQL filtering + BM25 over pure dense embeddings.
3. **Rule-and-exception gate (contracts, insurance policies, manuals):** Evaluate tree-based **Vectorless RAG** or small-to-big parent expansion rather than flat fixed-size chunks.

### 1. Contextual Retrieval & Deterministic Chunking
- Naive fixed character slicing cuts sentences, tables, and conditional clauses mid-thought, leaving pronoun-heavy fragments (`"this limit"`, `"the company"`) detached from entities and silently killing recall. Splitting on sentence boundaries with 10–20% overlap (`doc_id:idx`) preserves local coherence and addressable provenance.
- **Contextual Retrieval** prepends a compact 50–100 token document/section header or situating note (for example, `"Tenant Acme | Security Policy > API Keys"`) to each chunk **before** building both embeddings and BM25 postings—with zero query-time latency penalty. Remember that changing chunk size, overlap, or embedding models invalidates the index and forces full re-indexing.

### 2. Hybrid Retrieval: Okapi BM25 + Vectors + RRF
- **Okapi BM25** excels at exact identifiers (`HTTP_429`, `selectinload`, `INV-2048`, clause `14.2.b`), applying term-frequency saturation (`k1`) and length normalization (`b`), though it is blind to synonyms and negation.
- **Dense cosine similarity** captures semantic paraphrases where exact words differ, but blurs rare identifiers.
- Because BM25 scores are unbounded (`[0, ∞)`) while cosine scores sit in `[0, 1]` (or `[-1, 1]`), summing raw scores lets BM25 dominate. **Reciprocal Rank Fusion (RRF)** merges ranked lists using rank positions:
  `score(d) = sum(1 / (k + rank_i(d)))` (commonly `k = 60`).

### 3. Why Pre-Retrieval ACL Isolation Is Mandatory
Never run top-K retrieval across all tenants and filter afterward:
1. **Top-K Starvation:** Another tenant's high-scoring documents can fill all `top_k` slots, leaving the authorized caller with empty context despite valid documents existing.
2. **IDF & Rank Side-Channels:** Global document frequencies (`df`), `avgdl`, and rank positions shift depending on another tenant's private corpus.
3. **Semantic Cache Leakage:** If you deploy a semantic cache (`cosine >= 0.85–0.95`), cache lookups **must also be partitioned by `(tenant_id, roles, visibility)`**—an unpartitioned cache becomes an instant cross-tenant data-leak vector.

Filter strictly by `(tenant_id, roles, visibility)` **before** computing BM25 statistics, vector rankings, reranking, semantic cache hits, or context assembly.

### 4. Verified Grounding, Abstention & Measurable DoD
A production RAG Definition of Done requires:
- **Measured retrieval recall:** Benchmark top-K hit-rate against a golden set of `>=20` real user questions per document archetype (including multi-aspect and negation queries) before tuning prompts.
- **Provenance & abstention:** Every cited `[doc_id:idx]` tag must exist in the authorized evidence for that request, every factual sentence must retain lexical support against its cited chunks, and unsupported or ambiguous queries must **abstain** rather than extrapolate.
- **Explicit p95 latency & cost budget:** Budget across optional query rewriting, Stage-1 hybrid retrieval (ms), optional cross-encoder reranking of a bounded shortlist (`100–200 -> top 5–10`), and generation tokens.

## Recommended FDE Reading
- [Contextual retrieval in AI systems — Anthropic](https://www.anthropic.com/research/contextual-retrieval)
- [Prompt caching — Claude Platform Docs](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
- [How does RAG work?](https://outcomeschool.com/blog/retrieval-augmented-generation-rag)
