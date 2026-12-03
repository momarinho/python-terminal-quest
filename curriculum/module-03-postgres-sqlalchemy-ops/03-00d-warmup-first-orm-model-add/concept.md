## Beginner Warm-Up 1: Persisting an ORM Row

SQLAlchemy 2.0 maps Python classes to SQL tables via `DeclarativeBase`, `Mapped[...]`, and `mapped_column(...)`. Stage new objects with `session.add(...)` and persist them with `session.commit()`:

```python
def create_product(session: Session, sku: str, price_cents: int) -> Product:
    product = Product(sku=sku, price_cents=price_cents)
    session.add(product)
    session.commit()
    return product
```

### Challenge
`Base` and `Account` (`id`, `email`, `balance`) are already defined in `warmup.py`. Implement `add_account(session, email, balance)` to instantiate, persist, and return the `Account`.
