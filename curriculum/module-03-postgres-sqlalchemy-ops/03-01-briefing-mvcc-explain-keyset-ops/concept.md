## Briefing: PostgreSQL Internals, Query Plans & Zero-Downtime Ops

Moving from prototype SQL to high-concurrency production PostgreSQL requires understanding how the storage engine isolates concurrent transactions, how the planner chooses indexes, and how schema changes roll out safely while old and new application pods run side by side.

### Module 3 Architecture Pillars

1. **MVCC & Concurrency Control:**
   * PostgreSQL's Multi-Version Concurrency Control (MVCC) keeps tuple versions (`xmin`/`xmax`) so **readers never block writers and writers never block readers**.
   * Under default `READ COMMITTED` isolation, two concurrent transactions reading the same row can still overwrite each other (a **lost update**). Prevent this either pessimistically (`SELECT ... FOR UPDATE`) or optimistically with a `version` column (`WHERE id = :id AND version = :expected`, raising `StaleDataError` in SQLAlchemy).
   * Dead tuple versions left behind by updates/deletes are reclaimed asynchronously by `VACUUM` / `autovacuum` to prevent table bloat.

2. **`EXPLAIN (ANALYZE, BUFFERS)` & Composite Indexes:**
   * B-tree composite indexes follow the **leftmost-prefix rule**: place high-selectivity **equality** columns first, then **range or `ORDER BY`** columns (`(tenant_id, severity, created_at DESC)`). That lets PostgreSQL seek directly to the matching tenant/status slice already ordered by `created_at DESC` and stop at `LIMIT` without an extra sort node.
   * Plain `EXPLAIN` prints only planner **cost and row estimates**, which can mislead when table statistics are stale or skewed. `EXPLAIN (ANALYZE, BUFFERS)` actually executes the query (wrap writes in `BEGIN; ... ROLLBACK;`) to reveal **actual row counts**, scan/sort choices (`Index Scan` / `Index Only Scan` vs. `Seq Scan` or a `Sort` spilling to disk via `external merge`), and **shared buffer accounting** (`shared hit` from PostgreSQL's buffer cache vs. `shared read` from OS/disk).

3. **Keyset Cursor Pagination vs. `OFFSET`:**
   * `OFFSET 50000` still scans and discards 50,000 rows and drifts (duplicating or skipping items) when new rows arrive concurrently.
   * Keyset pagination filters by the last seen tuple `(created_at, id) < (:ts, :id)` and fetches `limit + 1` rows in $O(\log N)$ time.

4. **`FOR UPDATE SKIP LOCKED` & Expand-and-Contract:**
   * Workers polling a job table with `SELECT ... FOR UPDATE SKIP LOCKED` claim disjoint rows without blocking peer workers or needing a separate message broker at moderate throughput.
   * Zero-downtime migrations split breaking renames/drops into **Expand** (additive nullable column + dual-read/write), **Backfill** (bounded committed batches), and **Contract** (verify zero `NULL`s before enforcing `NOT NULL` and dropping legacy columns).
