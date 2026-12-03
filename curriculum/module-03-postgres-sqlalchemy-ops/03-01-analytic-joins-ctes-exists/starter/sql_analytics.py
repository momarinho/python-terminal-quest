import sqlite3


def high_value_customers(
    conn: sqlite3.Connection,
    min_total_cents: int,
) -> list[dict[str, int | str]]:
    """Query customers/orders (id, customer_id, amount_cents, status) -> [{'customer_id', 'name', 'total_cents', 'order_count'}].

    Exclude 'CANCELLED' orders, filter SUM >= min_total_cents, order by total_cents DESC, customer_id ASC.
    """
    # TODO: parameterized CTE + JOIN + GROUP BY + HAVING ordered by total_cents DESC, customer_id ASC
    _ = (conn, min_total_cents)
    return []


def customers_without_refunds(conn: sqlite3.Connection) -> list[int]:
    """Return sorted customer IDs that have zero rows in `refunds` (must be NULL-safe)."""
    # TODO: use NOT EXISTS (not NOT IN!)
    return []
