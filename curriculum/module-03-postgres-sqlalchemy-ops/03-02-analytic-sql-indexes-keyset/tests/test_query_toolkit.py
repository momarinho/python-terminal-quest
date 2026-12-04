import sqlite3

import pytest
from query_toolkit import (
    audit_index_health,
    create_audit_index,
    customers_without_refunds,
    decode_cursor,
    encode_cursor,
    fetch_feed_page,
    fetch_recent_alerts,
    high_value_customers,
)


def _setup_analytic_db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.executescript(
        """
        CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT NOT NULL);
        CREATE TABLE orders (
            id INTEGER PRIMARY KEY,
            customer_id INTEGER NOT NULL,
            amount_cents INTEGER NOT NULL,
            status TEXT NOT NULL
        );
        CREATE TABLE refunds (id INTEGER PRIMARY KEY, customer_id INTEGER);
        INSERT INTO customers (id, name) VALUES (1, 'Alice'), (2, 'Bob'), (3, 'Cara');
        INSERT INTO orders (id, customer_id, amount_cents, status) VALUES
            (10, 1, 5000, 'PAID'),
            (11, 1, 7000, 'PAID'),
            (12, 2, 15000, 'CANCELLED'),
            (13, 2, 6000, 'PAID'),
            (14, 3, 2500, 'PAID');
        INSERT INTO refunds (id, customer_id) VALUES (1, 2), (2, NULL);
        """
    )
    return conn


def test_high_value_customers_and_null_safe_anti_join() -> None:
    conn = _setup_analytic_db()
    assert high_value_customers(conn, 6000) == [
        {"customer_id": 1, "name": "Alice", "total_cents": 12000, "order_count": 2},
        {"customer_id": 2, "name": "Bob", "total_cents": 6000, "order_count": 1},
    ]
    assert customers_without_refunds(conn) == [1, 3]


def test_composite_index_eliminates_scan_on_explain_query_plan() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute(
        """
        CREATE TABLE audit_events (
            id INTEGER PRIMARY KEY,
            tenant_id TEXT NOT NULL,
            severity TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.executemany(
        "INSERT INTO audit_events (id, tenant_id, severity, message, created_at) VALUES (?, ?, ?, ?, ?)",
        [
            (1, "t1", "ERROR", "old", "2026-01-01T00:00:00Z"),
            (2, "t1", "ERROR", "new", "2026-01-02T00:00:00Z"),
            (3, "t2", "ERROR", "other", "2026-01-03T00:00:00Z"),
        ],
    )

    before = audit_index_health(conn, "t1", "ERROR", limit=5)
    assert before["has_full_scan"] is True
    assert any("USE TEMP B-TREE" in line.upper() for line in before["plan"])  # type: ignore[union-attr]

    create_audit_index(conn)
    after = audit_index_health(conn, "t1", "ERROR", limit=5)
    assert after["uses_index"] is True
    assert after["has_full_scan"] is False
    after_plan = [str(line).upper() for line in after["plan"]]  # type: ignore[attr-defined]
    assert len(after_plan) >= 1
    assert not any("USE TEMP B-TREE" in line for line in after_plan)

    raw_plan = [
        str(row[3]).upper()
        for row in conn.execute(
            "EXPLAIN QUERY PLAN SELECT id, message, created_at FROM audit_events "
            "WHERE tenant_id = ? AND severity = ? ORDER BY created_at DESC LIMIT ?",
            ("t1", "ERROR", 5),
        ).fetchall()
    ]
    raw_joined = " | ".join(raw_plan)
    assert "USING INDEX" in raw_joined
    assert "SCAN " not in raw_joined
    assert "USE TEMP B-TREE" not in raw_joined

    assert fetch_recent_alerts(conn, "t1", "ERROR", limit=5) == [
        (2, "new", "2026-01-02T00:00:00Z"),
        (1, "old", "2026-01-01T00:00:00Z"),
    ]


def test_keyset_pagination_handles_ties_live_inserts_and_bad_cursors() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute(
        """
        CREATE TABLE feed_events (
            id INTEGER PRIMARY KEY,
            title TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.executemany(
        "INSERT INTO feed_events (id, title, created_at) VALUES (?, ?, ?)",
        [
            (1, "e1", "2026-01-01T10:00:00Z"),
            (2, "e2", "2026-01-01T11:00:00Z"),
            (3, "e3", "2026-01-01T11:00:00Z"),
            (4, "e4", "2026-01-01T12:00:00Z"),
            (5, "e5", "2026-01-01T13:00:00Z"),
        ],
    )

    ts, item_id = decode_cursor(encode_cursor("2026-01-01T11:00:00Z", 3))
    assert (ts, item_id) == ("2026-01-01T11:00:00Z", 3)

    page1 = fetch_feed_page(conn, limit=2)
    assert [it["id"] for it in page1["items"]] == [5, 4]  # type: ignore[index]
    assert page1["has_more"] is True

    # Live insert newer than page 1 must not shift page 2
    conn.execute(
        "INSERT INTO feed_events (id, title, created_at) VALUES (6, 'e6-live', '2026-01-01T14:00:00Z')"
    )

    page2 = fetch_feed_page(conn, limit=2, cursor=str(page1["next_cursor"]))
    assert [it["id"] for it in page2["items"]] == [3, 2]  # type: ignore[index]
    assert page2["has_more"] is True

    page3 = fetch_feed_page(conn, limit=2, cursor=str(page2["next_cursor"]))
    assert [it["id"] for it in page3["items"]] == [1]  # type: ignore[index]
    assert page3["has_more"] is False
    assert page3["next_cursor"] is None

    with pytest.raises(ValueError):
        fetch_feed_page(conn, limit=0)
    with pytest.raises(ValueError):
        decode_cursor("not-valid-base64!")
