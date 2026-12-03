## Beginner Warm-Up 2: SQLAlchemy 2.0 `select()`

Build type-safe SQL queries from mapped model attributes (`Product.price_cents >= min_price`) and execute them with `session.scalars(stmt)`:

```python
def list_premium_skus(session: Session, min_price: int) -> list[str]:
    stmt = (
        select(Product.sku)
        .where(Product.price_cents >= min_price)
        .order_by(Product.sku)
    )
    return list(session.scalars(stmt).all())
```

### Challenge
Open `warmup.py` and implement `list_active_emails(session, min_balance)` returning sorted `Account.email` strings where `Account.balance >= min_balance`.
