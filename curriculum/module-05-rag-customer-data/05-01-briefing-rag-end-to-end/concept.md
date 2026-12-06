## Briefing: RAG End-to-End on Customer Data

In FDE engagements, frame RAG to customers as turning a **closed-book exam** (frozen model weights, zero private data access, confident hallucinations on unseen facts) into an **audited open-book workflow**. Production RAG splits cleanly into two phases—**indexing** (clean, chunk, situate, embed/post) and **query** (ACL filter, hybrid retrieval, optional reranking, grounded generation)—and follows one governing law: **retrieval bounds generation**. If the right evidence never enters the top-K context window, a larger LLM will still fabricate or hedge.

### 1. Architecture Discipline Before Complexity
Before provisioning a dedicated vector database, pass three gating checks:
1. **Small-corpus gate (`<200k` tokens / ~500 pages):** Stuff the prompt or use prompt caching instead of building a retrieval stack.
2. **Structured lookup gate (dates, amounts, SKUs):** Prefer SQL filtering + BM25 over pure dense embeddings.
3. **Rule-and-exception gate (contracts, insurance policies, manuals):** Evaluate tree-based **Vectorless RAG** or small-to-big parent expansion rather than flat fixed-size chunks.

### 2. Representations: Sparse, Dense, Late Interaction & Multimodal
- **Embeddings & ANN / HNSW:** Dense bi-encoder embeddings map text into a shared vector space so cosine similarity captures semantic paraphrases. Exact brute-force scan is `O(N)`; **HNSW** (Hierarchical Navigable Small World) builds a multi-layer proximity graph for sub-linear approximate nearest neighbor (ANN) search (`m`, `ef_construction`, `ef_search`). Watch the **filtered ANN trap**: applying restrictive tenant/ACL predicates *after* an HNSW graph scan causes recall collapse unless using pre-partitioning or iterative scan.
- **Sparse vs. Dense:** Sparse lexical scoring (**Okapi BM25** over an inverted index) excels at exact identifiers (`HTTP_429`, `SKU-48217`, clause `14.2.b`), while dense vectors recover synonyms and paraphrases. Fusing them with **Reciprocal Rank Fusion (RRF)** (`1 / (k + rank)`) avoids raw-score scale mismatch.
- **ColBERT (Late Interaction):** Stores per-token embeddings at index time and computes token-level `MaxSim` at query time—higher precision than bi-encoders and faster than full cross-encoders, at the cost of larger vector storage.
- **Multimodal (OCR & Image Embeddings):** Scanned PDFs, charts, and diagrams require either OCR/layout extraction (preserving tables and reading order) or multimodal vision-language embeddings (e.g., page-image embeddings) so visual facts are not silently dropped.

### 3. Query & Retrieval Paradigms: HyDE, Agentic RAG, GraphRAG, Vectorless RAG
- **HyDE (Hypothetical Document Embeddings):** Generates a hypothetical answer to bridge vocabulary gaps between short queries and long documents, then embeds that hypothesis for dense search. Useful for conceptual queries; dangerous when the query contains exact IDs or when the hypothesis hallucinates wrong entities.
- **Agentic RAG:** Gives an agent retrieval tools (lexical search, dense search, SQL, metadata filters) to iterate, reformulate queries, and inspect results until sufficiency criteria are met—trading higher latency/cost for multi-hop recall.
- **GraphRAG:** Extracts entities and relationships into a knowledge graph alongside chunks, enabling multi-hop traversal and entity-link boosting when questions span connected entities across multiple documents.
- **Vectorless RAG (Tree/Reasoning Retrieval):** Keeps structured documents intact as a hierarchical Table-of-Contents tree; the LLM navigates sections top-down and reads full unchunked passages, eliminating chunk-boundary splits on contracts and policies at the cost of multi-hop LLM latency.

### 4. Pre-Retrieval ACL Isolation & Groundedness
- Never filter tenant/role permissions *after* top-K retrieval: foreign-tenant hits cause **top-K starvation**, global BM25 `IDF`/`avgdl` shifts leak corpus statistics, and unpartitioned **semantic caches** leak answers across tenants.
- Enforce `(tenant_id, roles, visibility)` **before** retrieval, verify every `[doc_id:idx]` citation against authorized evidence, and abstain when support is missing.

## Recommended FDE Reading
- [Contextual retrieval in AI systems — Anthropic](https://www.anthropic.com/research/contextual-retrieval)
- [Prompt caching — Claude Platform Docs](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
- [How does RAG work?](https://outcomeschool.com/blog/retrieval-augmented-generation-rag)
- [What is Vectorless RAG? RAG Without Embeddings or a Vector Database](https://outcomeschool.com/blog/vectorless-rag)
