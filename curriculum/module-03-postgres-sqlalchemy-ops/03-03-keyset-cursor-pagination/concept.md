## Concept: Keyset (Cursor) Pagination vs. `OFFSET` Drift

`LIMIT 20 OFFSET 10000` forces the database to scan and discard 10,000 rows—and if a new row is inserted while a user paginates, row 20 shifts into page 2 as a **duplicate**!

### Deterministic Keyset Cursor `(created_at DESC, id DESC)` & Index Alignment
Filter directly past the last seen `(created_at, id)` pair using a composite tie-breaker comparison `WHERE (created_at, id) < (?, ?)` (or explicit `(created_at < ? OR (created_at = ? AND id < ?))`), and fetch **`limit + 1`** rows to detect `has_more` without a separate `COUNT(*)`!

For constant-time seeks on large tables, align a composite B-tree index with the exact sort order:
```sql
CREATE INDEX IF NOT EXISTS idx_articles_published_id
ON articles (published_at DESC, id DESC);

SELECT id, title, published_at
FROM articles
WHERE (published_at, id) < (?, ?)
ORDER BY published_at DESC, id DESC
LIMIT ?;  -- pass limit + 1
```

### Database Schema & URL-Safe Cursor Tokens
```sql
CREATE TABLE feed_events (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL
);
```
Encode `(created_at, item_id)` into an opaque cursor token using `base64.urlsafe_b64encode(...)`, and decode + validate with `base64.urlsafe_b64decode(...)` (raising `ValueError` on corrupt padding, missing delimiter, or non-integer `item_id`).

### Challenge
Implement `encode_cursor`, `decode_cursor`, and `fetch_feed_page(conn, limit=3, cursor=None)` querying `feed_events (id, title, created_at)` and returning `{"items": [{"id": int, "title": str, "created_at": str}, ...], "next_cursor": str | None, "has_more": bool}` in `keyset_pagination.py`.
