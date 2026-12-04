## Trade-Off Quiz: Production Database Architecture & Scaling

Experienced backend engineers earn trust not by adding infrastructure on autopilot, but by knowing when PostgreSQL already solves a problem cleanly—and when a naive SQL pattern quietly destroys write throughput or read latency at scale.

### Decision Axes Under Pressure

1. **PostgreSQL `FOR UPDATE SKIP LOCKED` vs. Dedicated Brokers (Kafka / RabbitMQ):**
   * Every external broker adds network hops, separate operational monitoring, and the **dual-write problem** (committing a database row while failing to publish to Kafka, or vice versa, unless you also maintain a Transactional Outbox).
   * When work items live in PostgreSQL and throughput is moderate (hundreds to low thousands of jobs/sec), `SELECT ... FOR UPDATE SKIP LOCKED` gives ACID job claiming inside the same transaction. Dedicated brokers earn their complexity only when you need multi-consumer pub/sub fan-out, long log replay, or >10k–50k msg/s ingestion.

2. **Index Write Amplification & HOT Updates:**
   * PostgreSQL stores table rows inside 8 KB **heap pages**, and each secondary index entry points to a physical tuple slot (`ctid`) on a heap page. Every `INSERT`, `UPDATE`, and `DELETE` normally has to maintain every index pointing to the table.
   * When an `UPDATE` modifies **only non-indexed columns** and the same heap page has free space (often reserved via `fillfactor`), PostgreSQL performs a **HOT (Heap-Only Tuple)** update: it chains the new tuple version inside that same heap page so **no index entries are updated**.
   * Modifying *any* column referenced by *any* index disables HOT updates, forcing PostgreSQL to allocate a new tuple location and insert new entries into **every single index** on that table—accelerating WAL growth, index bloat, and lock contention.

3. **Deep `OFFSET` Degradation:**
   * `OFFSET 200000 LIMIT 25` forces the engine to walk and discard 200,000 rows per page request—turning an innocent "Next Page" button into a CPU and buffer-cache DoS vector as tables grow.
