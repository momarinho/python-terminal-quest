## Trade-Offs: Vector Databases, Chunk Sizing & Two-Stage Reranking

Selecting RAG infrastructure is an exercise in **operational restraint** and **retrieval economics**, not chasing hype. Always benchmark retrieval hit-rate on a golden set (`>=20` real questions per document archetype) and enforce a p95 latency/cost budget before scaling infrastructure.

### 1. Storage & Retrieval Architecture: Context Stuffing vs `pgvector` + FTS vs Vector DB vs Vectorless RAG
- **Full-context / prompt caching (`<200k` tokens / ~500 pages):** Skip vector databases and chunking entirely—stuff the corpus into context or use prompt caching.
- **PostgreSQL + `pgvector` (HNSW) + `tsvector`/GIN FTS:** Ideal when data already lives in PostgreSQL, scale is in the thousands to low tens of millions of chunks, and authorization rules change dynamically (RBAC, team membership, document visibility). Pre-retrieval ACL filters execute inside the same ACID transaction as document mutations—eliminating dual-write drift between OLTP state and an external vector cluster. For structured queries (dates, amounts, SKUs), SQL filtering + BM25 also outperforms pure vector similarity.
- **Dedicated Vector DB:** Justified when vector volume reaches tens or hundreds of millions of embeddings, high-QPS ANN tuning dominates CPU/RAM, and vector indexing must scale independently from transactional OLTP storage.
- **Vectorless RAG (Tree / Reasoning Search):** For structured, rule-and-exception documents (contracts, insurance policies, technical manuals), keeping documents intact as a hierarchical ToC tree and letting an LLM walk top-down before reading full sections eliminates chunk-boundary splits, embedding ops, and blind negation misses (e.g., pulling coverage in Ch. 3 alongside waiting-period exceptions in Ch. 5). Trade-off: higher per-query LLM latency/cost, ineffective on unstructured logs/chats without headings, and needs a fast BM25/vector pre-filter above ~thousands of documents.

### 2. Chunk Granularity & Expansion Trade-Offs
- **Too small (`<60` tokens):** Strips away preconditions, headers, and cross-sentence logic; forces stitching many tiny fragments.
- **Too large (`>1,500` tokens):** Blurs vector representation across unrelated subtopics, inflates prompt token cost, triggers "lost-in-the-middle" distraction, and weakens citation specificity.
- **Answer-shaped sizing & small-to-big:** Target `200–300` tokens for FAQs, `500–800` tokens for policies/procedures (with 10–20% overlap and contextual headers), or `1000–1500` tokens with **small-to-big** (index sharp child chunks for precision, deduplicate and pass the full parent section to the LLM). Never exceed the embedding model's token limit (silent truncation drops tail facts), and avoid slow, threshold-sensitive semantic chunking or costly non-deterministic agentic chunking on bulk corpora.

### 3. Two-Stage Retrieval, Rerankers, Late Interaction & Caching
- **Bi-encoder vs Cross-encoder vs ColBERT:** Bi-encoders encode query and chunk independently (precomputable, ANN-fast, but lose fine token interaction and negation nuance). Cross-encoders attend jointly across `[query; chunk]`—too slow (`O(N)`) for full corpora, ideal for Stage-2 reranking of a **bounded, already ACL-authorized** shortlist (`100–200` candidates, or `30–50` under tight latency budgets, down to top `5–10`). **ColBERT (Late Interaction)** stores per-token embeddings at index time and computes fast MaxSim at query time—more precise than bi-encoders and faster than cross-encoders, at the cost of much larger vector storage.
- **Query transforms & semantic caching:** Use Multi-Query RRF (`n ≈ 3` angles) or standalone conversational rewrites only when multi-part or coreference queries fail single-shot recall (and pair with reranking to prune tail noise). If deploying a semantic cache (`cosine >= 0.85–0.95`), strictly partition cache entries by `(tenant_id, roles, visibility)` and reject overly low thresholds (`0.50`) that cause cross-entity collisions.

### 4. FDE Field-Delivery: Baseline Qualification, When NOT to Use Agents & Shadow Rollouts
* **Measure a baseline before touching retrieval or LLMs:** Qualify ambiguous "search feels bad" client requests with a golden evaluation set measuring current `Recall@K`, `p95` latency, and support deflection rate before adding embeddings, rerankers, or agents.
* **Know when NOT to use agentic RAG:** Deterministic SQL filters + hybrid `BM25/pgvector` beat multi-step retrieval agents on latency, USD cost, and debuggability whenever single-pass ACL-scoped retrieval already hits your golden `Recall@K` gate.
* **Shadow-mode & Wave-1 rollout with rollback gates:** Run new chunkers or rerankers in shadow mode alongside the existing baseline, then launch Wave 1 to a narrow tenant slice with pre-agreed rollback gates (`Recall@K`, `p95` latency ceiling, USD/query cap, and deterministic extractive/human fallback).

## Recommended FDE Reading
- [pgvector README (HNSW, Filtering, Multitenancy & Hybrid Search)](https://github.com/pgvector/pgvector)
- [12.9. Preferred Index Types for Text Search — PostgreSQL Docs](https://www.postgresql.org/docs/current/textsearch-indexes.html)
- [How does a Reranker work?](https://outcomeschool.com/blog/how-does-a-reranker-work)
