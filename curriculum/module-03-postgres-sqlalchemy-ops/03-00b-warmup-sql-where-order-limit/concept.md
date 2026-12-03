## Beginner Warm-Up 2: `WHERE`, `ORDER BY` & `LIMIT`

Filtering, multi-column deterministic sorting, and `LIMIT` bounds form the backbone of SQL analytics and pagination:

```python
import sqlite3

def top_players(conn: sqlite3.Connection, min_xp: int, max_rows: int) -> list[str]:
    rows = conn.execute(
        "SELECT handle FROM players WHERE xp >= ? ORDER BY xp DESC, handle ASC LIMIT ?",
        (min_xp, max_rows),
    ).fetchall()
    return [str(r[0]) for r in rows]
```

### Challenge
The test harness creates `items (sku TEXT NOT NULL, qty INTEGER NOT NULL)`. Open `warmup.py` and implement `top_skus(conn, min_qty, limit)` returning up to `limit` SKU strings with `qty >= min_qty`, ordered by `qty DESC, sku ASC`.
