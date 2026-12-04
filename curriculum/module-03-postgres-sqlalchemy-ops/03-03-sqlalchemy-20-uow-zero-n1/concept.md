## SQLAlchemy 2.0 Unit of Work, DTO Boundaries & Zero-N+1

Returning raw ORM instances across service boundaries causes `DetachedInstanceError` once the `Session` closes, while accessing lazy relationships inside a loop silently triggers **1 + 2N** SQL queries.

### Models & Schemas (`models.py`, `schemas.py`)

* `models.py` defines SQLAlchemy 2.0 `Mapped[...]` models: `Customer` (`id`, `email`, `name`, `subscriptions`, `orders`), `Subscription` (`id`, `plan`, `active`, `customer_id`), `Order` (`id`, `customer_id`, `status`, `customer`, `items`), and `OrderItem` (`id`, `order_id`, `sku`, `qty`).
* `schemas.py` defines Pydantic v2 DTOs using `ConfigDict(from_attributes=True)`: `SubscriptionDTO`, `CustomerDTO`, `OrderItemDTO`, and `OrderSummaryDTO` (`id`, `customer_email`, `customer_name`, `status`, `items`).

### Service Contracts (`service.py`)

1. **`count_queries(engine: Engine) -> Iterator[list[str]]`:**
   * Context manager attaching a SQLAlchemy `before_cursor_execute` listener on `engine` that appends each executed SQL statement to a yielded `list[str]`, and removes the listener in `finally`.
   * SQLAlchemy's `before_cursor_execute` hook invokes listeners with a **6-argument signature**:
     `(conn, cursor, statement, parameters, context, executemany)`
     where `conn` is the SQLAlchemy `Connection`, `cursor` is the underlying DBAPI cursor, `statement` is the SQL string, `parameters` holds the bound parameters, `context` is the `ExecutionContext | None`, and `executemany` is a `bool`. Your listener must accept all 6 positional arguments (or `statement` at index 2 with `*_args`) and record `statement`.

2. **`register_customer_with_subscription(engine: Engine, email: str, name: str, plan: str) -> CustomerDTO`:**
   * Strip `email`, `name`, `plan` (lowercasing `email` and `plan`); raise `ValueError` if any is blank.
   * Inside `with Session(engine) as session, session.begin():`, persist `Customer` + `Subscription(plan=..., active=True)`, call `session.flush()` so primary keys exist before returning, and map via `CustomerDTO.model_validate(customer)` while the session is still open.

3. **`get_customer_summary(engine: Engine, customer_id: int) -> CustomerDTO | None`:**
   * Query `Customer` with `selectinload(Customer.subscriptions)` and return `CustomerDTO.model_validate(customer)` or `None`.

4. **`list_orders_zero_n1(session: Session, limit: int = 25, min_total_qty: int = 0) -> list[OrderSummaryDTO]`:**
   * Load `Order` rows ordered by `Order.id` up to `limit` using `joinedload(Order.customer)` (to-one) and `selectinload(Order.items)` (to-many), calling `.unique().all()` on `session.scalars(stmt)`.
   * Keep orders whose `sum(item.qty for item in order.items) >= min_total_qty`, returning `OrderSummaryDTO` instances in **`<= 2` SQL queries** total.
