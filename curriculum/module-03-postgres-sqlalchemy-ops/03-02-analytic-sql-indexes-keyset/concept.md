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
   * `create_audit_index(conn) -> None`: Create `CREATE INDEX IF NOT EXISTS idx_audit_tenant_sev_ts ON audit_events (...)` with equality columns first and sort column last (`tenant_id, severity, created_at DESC`).
   * `fetch_recent_alerts(conn, tenant_id, severity, limit=10) -> list[tuple[int, str, str]]`: Return `(id, message, created_at)` filtered by `tenant_id` and `severity`, newest `created_at` first.
   * `audit_index_health(conn, tenant_id, severity, limit=10) -> dict[str, object]`: Run `EXPLAIN QUERY PLAN` on the alert query (inspecting column index `3`) and return `{"uses_index": bool, "has_full_scan": bool, "plan": list[str]}` (`"USING INDEX"` indicates index usage; `"SCAN "` indicates a full table scan).

3. **Keyset Cursor Pagination:**
   * `encode_cursor(created_at, item_id) -> str` and `decode_cursor(cursor) -> tuple[str, int]`: URL-safe base64 encoding of `"{created_at}|{item_id}"`. `decode_cursor` must raise `ValueError` on malformed cursors.
   * `fetch_feed_page(conn, limit=3, cursor=None) -> dict[str, object]`: Validate `limit >= 1` (`ValueError` otherwise). Fetch `limit + 1` rows ordered by `(created_at DESC, id DESC)` using `(created_at < ?) OR (created_at = ? AND id < ?)` when `cursor` is provided. Return `{"items": [{"id", "title", "created_at"}, ...], "next_cursor": str | None, "has_more": bool}`.
