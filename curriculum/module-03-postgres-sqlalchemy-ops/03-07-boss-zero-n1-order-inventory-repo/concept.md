## Boss Fight: Zero-N+1 Order & Inventory Reservation Repository

Combine everything from Module 3 into an atomic, concurrency-safe order and inventory reservation repository using SQLAlchemy 2.0, optimistic locking, Pydantic v2 DTOs, and strict query budgets.

### Models & DTOs (`models.py`, `schemas.py`)

* `models.py`:
  * `Product`: `id`, `sku` (unique), `stock`, `version` (`__mapper_args__ = {"version_id_col": version}`).
  * `Order`: `id`, `customer_email`, `status` (default `"RESERVED"`), `lines: Mapped[list[OrderLine]]` (`cascade="all, delete-orphan"`).
  * `OrderLine`: `id`, `order_id`, `sku`, `qty`, `order`.
* `schemas.py`: `OrderLineDTO` (`sku`, `qty`), `OrderDTO` (`id`, `customer_email`, `status`, `lines`), and `ProductDTO` (`sku`, `stock`, `version`), all configured with `ConfigDict(from_attributes=True)`.

### Repository Contracts (`repository.py`)

1. **Exceptions:** `InsufficientStockError(Exception)` and `ReservationConflictError(Exception)`.

2. **`reserve_order(session: Session, customer_email: str, items: list[tuple[str, int]]) -> OrderDTO`:**
   * Normalize `customer_email` (`strip().lower()`) and strip SKUs; raise `ValueError` if email is blank, `items` is empty, any SKU is blank, or any `qty <= 0`.
   * Load all requested `Product` rows in **one** `SELECT ... WHERE Product.sku.in_(skus)` query (no per-SKU query loop!).
   * Raise `ValueError` for unknown SKUs and `InsufficientStockError` if `product.stock < qty` (checking sequentially on loaded objects so duplicate SKUs in `items` also respect total stock).
   * Decrement `product.stock -= qty`, create `Order(customer_email=clean_email, status="RESERVED", lines=...)`, add to session, and `session.flush()` (converting `StaleDataError` to `ReservationConflictError`). Return `OrderDTO.model_validate(order)`.

3. **`cancel_order(session: Session, order_id: int) -> OrderDTO`:**
   * Load `Order` with `selectinload(Order.lines)`. Raise `ValueError` if missing or already `"CANCELLED"`.
   * Load all referenced `Product` rows in one `IN` query, restore `product.stock += line.qty`, set `order.status = "CANCELLED"`, `session.flush()` (`StaleDataError -> ReservationConflictError`), and return `OrderDTO.model_validate(order)`.

4. **`list_orders_dto(session: Session, status: str | None = None, limit: int = 50) -> list[OrderDTO]`:**
   * Eagerly load `Order.lines` via `selectinload` (ordered by `Order.id`, optional `status` filter, `limit`) in **`<= 2` SQL queries**.

5. **`get_product_dto(session: Session, sku: str) -> ProductDTO | None`:**
   * Return `ProductDTO.model_validate(product)` or `None`.
