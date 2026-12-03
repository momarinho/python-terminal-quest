## Beginner Warm-Up 1: Parameterized `INSERT` & `COUNT(*)`

Always bind values with `?` placeholders in `sqlite3` instead of string interpolation (`f"..."`), preventing SQL injection and quote-escaping bugs:

```python
import sqlite3

def log_event(conn: sqlite3.Connection, message: str) -> None:
    conn.execute("INSERT INTO events (message) VALUES (?)", (message,))

def count_events(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COUNT(*) FROM events").fetchone()
    return int(row[0]) if row else 0
```

### Challenge
The test harness creates `items (sku TEXT NOT NULL, qty INTEGER NOT NULL)`. Open `warmup.py` and implement `insert_item(conn, sku, qty)` and `count_items(conn)`.
