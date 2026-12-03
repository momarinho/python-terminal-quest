## Trade-Offs: Vector Databases, Chunk Sizing & Two-Stage Reranking

Selecting RAG infrastructure is an exercise in **operational restraint** and **retrieval economics**, not chasing hype.

### 1. Dedicated Vector DB vs PostgreSQL (`pgvector` + FTS)
- **PostgreSQL + `pgvector` + `tsvector`:** Ideal when your data already lives in PostgreSQL, scale is in the thousands to low tens of millions of chunks, and authorization rules change dynamically (RBAC, team membership, document visibility). Pre-retrieval ACL filters execute inside the same ACID transaction as document mutations—eliminating dual-write drift between a primary database and an external vector cluster.
- **Dedicated Vector DB:** Justified when vector volume reaches tens or hundreds of millions of embeddings, high-QPS ANN tuning dominates CPU/RAM, and vector indexing must scale independently from transactional OLTP storage.

### 2. Chunk Granularity Trade-Offs
- **Too small (e.g., <60 tokens):** Strips away preconditions, headers, and cross-sentence logic; requires stitching many tiny chunks together.
- **Too large (e.g., >1,500 tokens):** Blurs vector representation across multiple unrelated subtopics, inflates prompt token cost, and weakens citation specificity.
- **Sweet spot:** Sentence-aligned overlapping chunks (~200–400 tokens) enriched with compact hierarchical context headers.

### 3. Two-Stage Retrieval & Reranking
- **Stage 1 (Candidate Generation):** Fast, sub-linear or lightweight hybrid retrieval (BM25 + dense ANN fused via RRF) narrows 400k chunks down to ~30–50 candidates.
- **Stage 2 (Reranking):** A higher-precision cross-encoder inspects `(query, chunk)` pairs jointly only on those ~30–50 **already ACL-authorized** candidates to produce the final `top_k` context.
