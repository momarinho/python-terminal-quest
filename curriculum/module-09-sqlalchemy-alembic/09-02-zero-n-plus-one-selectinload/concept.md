## Concept: Eliminating N+1 Queries (`joinedload` & `selectinload`)

By default, SQLAlchemy relationships lazy-load on attribute access. Fetching 25 parent rows and iterating `parent.children` fires **1 + 25 = 26 SQL queries**!

### Choosing `joinedload` vs. `selectinload`
* **`joinedload(Parent.to_one)`:** Joins a `N:1` or `1:1` parent in the **same** `SELECT` (1 query total, zero row explosion).
* **`selectinload(Parent.to_many)`:** Fires **one** `SELECT ... WHERE parent_id IN (...)` batch query for all child collections—keeping total queries constant (`O(1)` queries regardless of `N` rows!).

### Automated Query-Budget Guards (`before_cursor_execute`)
Senior engineers verify zero-N+1 in `pytest` by attaching a temporary SQLAlchemy `event.listen(engine, "before_cursor_execute", _on_sql)` 6-argument hook inside a `@contextmanager` and removing it in `finally:`:

```python
from sqlalchemy import event

def _on_sql(_conn: object, _cursor: object, statement: str, *_args: object) -> None:
    log.append(statement)

event.listen(engine, "before_cursor_execute", _on_sql)
try:
    ...
finally:
    event.remove(engine, "before_cursor_execute", _on_sql)
```

When using `joinedload(...)` alongside collections on a query, call `.unique().all()` on `session.scalars(stmt)` so SQLAlchemy deduplicates joined parent instances cleanly:
```python
stmt = (
    select(Playlist)
    .options(joinedload(Playlist.creator), selectinload(Playlist.tracks))
    .order_by(Playlist.id)
    .limit(20)
)
playlists = session.scalars(stmt).unique().all()
```

### Challenge
Implement `count_queries(engine)`, fix `fetch_orders_summary(session, limit=25)`, and implement `fetch_high_volume_orders(session, min_total_qty, limit=25)` (returning `{"order_id", "buyer", "total_qty", "item_skus"}` dicts for orders with `total_qty >= min_total_qty`) in `repository.py` executing in **`<= 2` SQL queries**!
