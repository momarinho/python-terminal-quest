## Beginner Warm-Up 3: `GROUP BY` & `SUM()`

Let SQL aggregate rows directly in the database engine instead of scanning every row into Python:

```python
import sqlite3

def sum_sales_by_region(conn: sqlite3.Connection) -> dict[str, int]:
    rows = conn.execute(
        "SELECT region, SUM(amount) FROM sales GROUP BY region ORDER BY region"
    ).fetchall()
    return {str(row[0]): int(row[1]) for row in rows}
```

### Challenge
The test harness creates `stock (warehouse TEXT NOT NULL, qty INTEGER NOT NULL)`. Open `warmup.py` and implement `sum_qty_by_warehouse(conn)` returning `{warehouse: total_qty}` (and `{}` if the table is empty).
