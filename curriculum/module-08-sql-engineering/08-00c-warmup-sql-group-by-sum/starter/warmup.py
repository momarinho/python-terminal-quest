import sqlite3


def sum_qty_by_warehouse(conn: sqlite3.Connection) -> dict[str, int]:
    """Query `stock(warehouse, qty)` and return {warehouse: total_qty}."""
    return {}
