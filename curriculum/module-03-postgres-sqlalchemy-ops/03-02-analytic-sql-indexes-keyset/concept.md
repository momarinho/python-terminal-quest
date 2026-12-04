## Analytic SQL, Composite Indexes & Keyset Cursor Pagination

Production query work combines three fundamentals: set-based analytic aggregation, index layouts matched to actual predicates/sorts, and cursor pagination that stays $O(\log N)$ even under concurrent writes.

### Database Schemas

* `customers(id INTEGER PRIMARY KEY, name TEXT NOT NULL)`
* `orders(id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL, amount_cents INTEGER NOT NULL, status TEXT NOT NULL)`
* `refunds(id INTEGER PRIMARY KEY, customer_id INTEGER)` *(nullable `customer_id`)*
* `audit_events(id INTEGER PRIMARY KEY, tenant_id TEXT NOT NULL, severity TEXT NOT NULL, message TEXT NOT NULL, created_at TEXT NOT NULL)`
* `feed_events(id INTEGER PRIMARY KEY, title TEXT NOT NULL, created_at TEXT NOT NULL)`

### Contracts (`query_toolkit.py`)

1. **Analytic Queries:**
   * `high_value_customers(conn, min_total_cents) -> list[dict[str, int | str]]`: Use a CTE + `JOIN` to sum non-`'CANCELLED'` `orders` per customer where `SUM(amount_cents) >= min_total_cents`, returning dicts `{"customer_id", "name", "total_cents", "order_count"}` ordered by `total_cents DESC, c.id ASC`.
   * `customers_without_refunds(conn) -> list[int]`: Return sorted customer IDs with zero matching rows in `refunds`. Must be `NULL`-safe (use `NOT EXISTS`, never `NOT IN` when `refunds.customer_id` can be `NULL`).

2. **Composite Indexes & `EXPLAIN QUERY PLAN`:**
   * `create_audit_index(conn) -> None`: Create `CREATE INDEX IF NOT EXISTS idx_audit_tenant_sev_ts ON audit_events (...)` with equality columns first and the sort column last (`tenant_id, severity, created_at DESC`). Including `created_at DESC` lets the B-tree satisfy both the `WHERE` equality filters and `ORDER BY created_at DESC` in a single index walk, eliminating both full table scans and temporary sort steps (`USE TEMP B-TREE FOR ORDER BY` must **not** appear in `EXPLAIN QUERY PLAN`).
   * `fetch_recent_alerts(conn, tenant_id, severity, limit=10) -> list[tuple[int, str, str]]`: Return `(id, message, created_at)` filtered by `tenant_id` and `severity`, newest `created_at` first.
   * `audit_index_health(conn, tenant_id, severity, limit=10) -> dict[str, object]`: Run `EXPLAIN QUERY PLAN` on the alert query (inspecting column index `3`) and return `{"uses_index": bool, "has_full_scan": bool, "plan": list[str]}` (`"USING INDEX"` indicates index usage; `"SCAN "` indicates a full table scan; `"USE TEMP B-TREE"` indicates an extra in-memory sort because the index does not cover `ORDER BY`).

3. **Keyset Cursor Pagination & Row-Value Comparison:**
   * `encode_cursor(created_at, item_id) -> str` and `decode_cursor(cursor) -> tuple[str, int]`: URL-safe base64 encoding of `"{created_at}|{item_id}"`. `decode_cursor` must raise `ValueError` on malformed cursors (including empty timestamp or non-integer `item_id`).
   * `fetch_feed_page(conn, limit=3, cursor=None) -> dict[str, object]`: Validate `limit >= 1` (`ValueError` otherwise). Fetch `limit + 1` rows ordered by `(created_at DESC, id DESC)` to determine `has_more` without a separate `COUNT(*)`, slice `[:limit]`, and return `{"items": [{"id", "title", "created_at"}, ...], "next_cursor": str | None, "has_more": bool}`.
   * **Row-Value Keyset `(created_at, id) < (:ts, :id)` vs. `OR`-Expansion:** When `cursor` is provided, prefer the tuple/row-value predicate `(created_at, id) < (?, ?)` (supported by PostgreSQL and SQLite 3.15+). Unlike the logically equivalent expanded form `(created_at < ?) OR (created_at = ? AND id < ?)`—which older or simpler query planners often execute as a wider index scan + filter or bitmap `OR` scan—a row-value comparison lets the planner perform a **single contiguous B-tree range scan** when paired with a composite index on `(created_at DESC, id DESC)`, while breaking timestamp ties deterministically on `id`.
