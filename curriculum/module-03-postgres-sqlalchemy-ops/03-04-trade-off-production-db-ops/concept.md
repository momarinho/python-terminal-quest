## Trade-Off Quiz: Production Database Architecture & Scaling

Experienced backend engineers earn trust not by adding infrastructure on autopilot, but by knowing when PostgreSQL already solves a problem cleanly—and when a naive SQL pattern quietly destroys write throughput or read latency at scale.

### Decision Axes Under Pressure

1. **PostgreSQL `FOR UPDATE SKIP LOCKED` vs. Dedicated Brokers (Kafka / RabbitMQ):**
   * Every external broker adds network hops, separate operational monitoring, and the **dual-write problem** (committing a database row while failing to publish to Kafka, or vice versa, unless you also maintain a Transactional Outbox).
   * When work items live in PostgreSQL and throughput is moderate (hundreds to low thousands of jobs/sec), `SELECT ... FOR UPDATE SKIP LOCKED` gives ACID job claiming inside the same transaction. Dedicated brokers earn their complexity only when you need multi-consumer pub/sub fan-out, long log replay, or >10k–50k msg/s ingestion.

2. **Index Write Amplification & HOT Updates:**
   * Indexes accelerate `SELECT`s, but **every `INSERT`, `UPDATE`, and `DELETE` must maintain every index** pointing to the modified table.
   * Worse, in PostgreSQL, modifying *any* indexed column disables **HOT (Heap-Only Tuple)** updates, forcing new entries in every single index on that table and accelerating index bloat and lock contention.

3. **Deep `OFFSET` Degradation:**
   * `OFFSET 200000 LIMIT 25` forces the engine to walk and discard 200,000 rows per page request—turning an innocent "Next Page" button into a CPU and buffer-cache DoS vector as tables grow.
