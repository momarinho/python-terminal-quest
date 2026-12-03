import base64
import sqlite3

_ALERT_QUERY = """
SELECT id, message, created_at
FROM audit_events
WHERE tenant_id = ? AND severity = ?
ORDER BY created_at DESC
LIMIT ?
"""


def high_value_customers(
    conn: sqlite3.Connection,
    min_total_cents: int,
) -> list[dict[str, int | str]]:
    """Return [{'customer_id', 'name', 'total_cents', 'order_count'}] for non-cancelled totals >= min_total_cents."""
    sql = """
    WITH customer_totals AS (
        SELECT
            customer_id,
            SUM(amount_cents) AS total_cents,
            COUNT(*) AS order_count
        FROM orders
        WHERE status != 'CANCELLED'
        GROUP BY customer_id
        HAVING SUM(amount_cents) >= ?
    )
    SELECT
        c.id AS customer_id,
        c.name AS name,
        ct.total_cents AS total_cents,
        ct.order_count AS order_count
    FROM customers c
    JOIN customer_totals ct ON ct.customer_id = c.id
    ORDER BY ct.total_cents DESC, c.id ASC
    """
    rows = conn.execute(sql, (min_total_cents,)).fetchall()
    return [
        {
            "customer_id": int(r[0]),
            "name": str(r[1]),
            "total_cents": int(r[2]),
            "order_count": int(r[3]),
        }
        for r in rows
    ]


def customers_without_refunds(conn: sqlite3.Connection) -> list[int]:
    """Return sorted customer IDs that have zero rows in `refunds` (must be NULL-safe)."""
    sql = """
    SELECT c.id
    FROM customers c
    WHERE NOT EXISTS (
        SELECT 1 FROM refunds r WHERE r.customer_id = c.id
    )
    ORDER BY c.id ASC
    """
    return [int(row[0]) for row in conn.execute(sql).fetchall()]


def create_audit_index(conn: sqlite3.Connection) -> None:
    """Create the optimal composite index on `audit_events` for (tenant_id, severity, created_at DESC)."""
    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_audit_tenant_sev_ts
        ON audit_events (tenant_id, severity, created_at DESC)
        """
    )


def fetch_recent_alerts(
    conn: sqlite3.Connection,
    tenant_id: str,
    severity: str,
    limit: int = 10,
) -> list[tuple[int, str, str]]:
    """Return [(id, message, created_at)] filtered by tenant_id + severity, newest created_at first."""
    rows = conn.execute(_ALERT_QUERY, (tenant_id, severity, limit)).fetchall()
    return [(int(r[0]), str(r[1]), str(r[2])) for r in rows]


def audit_index_health(
    conn: sqlite3.Connection,
    tenant_id: str,
    severity: str,
    limit: int = 10,
) -> dict[str, object]:
    """Return {'uses_index': bool, 'has_full_scan': bool, 'plan': list[str]} from EXPLAIN QUERY PLAN."""
    rows = conn.execute(f"EXPLAIN QUERY PLAN {_ALERT_QUERY}", (tenant_id, severity, limit)).fetchall()
    plan = [str(row[3]) for row in rows]
    joined = " | ".join(plan).upper()
    return {
        "uses_index": "USING INDEX" in joined,
        "has_full_scan": "SCAN " in joined,
        "plan": plan,
    }


def encode_cursor(created_at: str, item_id: int) -> str:
    """Encode (created_at, item_id) into a URL-safe base64 cursor string."""
    raw = f"{created_at}|{item_id}".encode()
    return base64.urlsafe_b64encode(raw).decode("ascii")


def decode_cursor(cursor: str) -> tuple[str, int]:
    """Decode cursor string back into (created_at, item_id); raise ValueError if malformed."""
    try:
        decoded = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
        ts_part, id_part = decoded.rsplit("|", 1)
        if not ts_part:
            raise ValueError("Empty timestamp in cursor")
        return ts_part, int(id_part)
    except Exception as exc:
        raise ValueError(f"Invalid cursor: {cursor!r}") from exc


def fetch_feed_page(
    conn: sqlite3.Connection,
    limit: int = 3,
    cursor: str | None = None,
) -> dict[str, object]:
    """Fetch a keyset page ordered by (created_at DESC, id DESC) using limit+1 lookahead."""
    if limit < 1:
        raise ValueError("limit must be >= 1")

    if cursor is None:
        rows = conn.execute(
            """
            SELECT id, title, created_at
            FROM feed_events
            ORDER BY created_at DESC, id DESC
            LIMIT ?
            """,
            (limit + 1,),
        ).fetchall()
    else:
        cursor_ts, cursor_id = decode_cursor(cursor)
        rows = conn.execute(
            """
            SELECT id, title, created_at
            FROM feed_events
            WHERE (created_at < ?) OR (created_at = ? AND id < ?)
            ORDER BY created_at DESC, id DESC
            LIMIT ?
            """,
            (cursor_ts, cursor_ts, cursor_id, limit + 1),
        ).fetchall()

    has_more = len(rows) > limit
    page_rows = rows[:limit]
    items = [
        {"id": int(r[0]), "title": str(r[1]), "created_at": str(r[2])}
        for r in page_rows
    ]
    next_cursor = (
        encode_cursor(str(items[-1]["created_at"]), int(items[-1]["id"]))
        if has_more and items
        else None
    )
    return {
        "items": items,
        "next_cursor": next_cursor,
        "has_more": has_more,
    }
