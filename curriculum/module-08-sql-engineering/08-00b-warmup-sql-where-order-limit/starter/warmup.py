import sqlite3


def top_skus(conn: sqlite3.Connection, min_qty: int, limit: int) -> list[str]:
    """Query `items(sku, qty)` and return top `limit` SKUs with qty >= min_qty, ordered by qty DESC then sku ASC."""
    return []
