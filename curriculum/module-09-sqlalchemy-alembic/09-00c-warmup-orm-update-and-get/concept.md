## Beginner Warm-Up 3: Primary-Key Lookup & Dirty Tracking

Look up a row by primary key with `session.get(Model, pk)`. SQLAlchemy's Session tracks attribute mutations automatically and persists them on `session.commit()`:

```python
def restock_product(session: Session, product_id: int, qty: int) -> Product | None:
    item = session.get(Product, product_id)
    if item is None:
        return None
    item.stock += qty
    session.commit()
    return item
```

### Challenge
Open `warmup.py` and implement `credit_account(session, account_id, delta)` to add `delta` to the matching `Account`'s `balance` and commit, or return `None` if no row exists.
