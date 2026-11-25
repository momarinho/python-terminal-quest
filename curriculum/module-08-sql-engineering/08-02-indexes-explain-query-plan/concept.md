## Concept: Composite Indexes & `EXPLAIN QUERY PLAN`

Full table scans (`SCAN table`) grow linearly `O(N)` as rows accumulate. A well-ordered B-tree **composite index** turns equality + range/sort queries into `O(log N)` index seeks (`SEARCH table USING INDEX ...`).

### Leftmost-Prefix & Equality-First Rule
For a query filtering `WHERE branch_id = ? AND status = ? ORDER BY due_at DESC LIMIT 20`:
* Put **equality** columns first (`branch_id, status`), followed by the **sort/range** column (`due_at DESC`).
* **SQLite vs. PostgreSQL:** In SQLite, inspect plans with `EXPLAIN QUERY PLAN <sql>`; in PostgreSQL, run `EXPLAIN (ANALYZE, BUFFERS) <sql>` to verify `Index Scan` / `Index Only Scan` and buffer hits.

```sql
CREATE INDEX IF NOT EXISTS idx_loans_branch_status_due
ON library_loans (branch_id, status, due_at DESC);
```

### Database Schema & Reading `EXPLAIN QUERY PLAN` in Python
```sql
CREATE TABLE audit_events (
    id INTEGER PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    severity TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL
);
```
In SQLite, `conn.execute(f"EXPLAIN QUERY PLAN {sql}", params).fetchall()` returns **4-tuples** `(selectid, order, from_id, detail)`, where `str(row[3])` holds the human-readable plan description (`"SCAN ..."` vs `"SEARCH ... USING INDEX ..."`):
```python
plan_lines = [str(row[3]) for row in conn.execute(f"EXPLAIN QUERY PLAN {query}", params)]
joined = " | ".join(line.upper() for line in plan_lines)
uses_index = "USING INDEX" in joined
has_full_scan = "SCAN " in joined
```

### Challenge
Implement `create_audit_index`, `fetch_recent_alerts`, `explain_alerts_plan`, and `audit_index_health` (`uses_index`: `"USING INDEX"` in uppercased plan lines; `has_full_scan`: `"SCAN "` in uppercased plan lines) in `index_tuning.py` so `EXPLAIN QUERY PLAN` uses `SEARCH AUDIT_EVENTS USING INDEX` with zero `SCAN`.
