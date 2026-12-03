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
    _ = (conn, min_total_cents)
    return []


def customers_without_refunds(conn: sqlite3.Connection) -> list[int]:
    """Return sorted customer IDs that have zero rows in `refunds` (must be NULL-safe)."""
    _ = conn
    return []


def create_audit_index(conn: sqlite3.Connection) -> None:
    """Create the optimal composite index on `audit_events` for (tenant_id, severity, created_at DESC)."""
    _ = conn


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
    _ = (conn, tenant_id, severity, limit)
    return {"uses_index": False, "has_full_scan": True, "plan": []}


def encode_cursor(created_at: str, item_id: int) -> str:
    """Encode (created_at, item_id) into a URL-safe base64 cursor string."""
    _ = (base64, created_at, item_id)
    return ""


def decode_cursor(cursor: str) -> tuple[str, int]:
    """Decode cursor string back into (created_at, item_id); raise ValueError if malformed."""
    _ = cursor
    raise ValueError("Not implemented")


def fetch_feed_page(
    conn: sqlite3.Connection,
    limit: int = 3,
    cursor: str | None = None,
) -> dict[str, object]:
    """Fetch a keyset page ordered by (created_at DESC, id DESC) using limit+1 lookahead."""
    _ = (conn, limit, cursor)
    return {"items": [], "next_cursor": None, "has_more": False}
