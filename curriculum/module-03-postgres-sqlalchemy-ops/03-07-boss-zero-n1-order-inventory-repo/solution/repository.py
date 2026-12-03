from models import Order, OrderLine, Product
from schemas import OrderDTO, ProductDTO
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.orm.exc import StaleDataError


class InsufficientStockError(Exception):
    """Raised when requested quantity exceeds available product stock."""


class ReservationConflictError(Exception):
    """Raised on optimistic lock conflict during order reservation or cancellation."""


def reserve_order(
    session: Session,
    customer_email: str,
    items: list[tuple[str, int]],
) -> OrderDTO:
    """Atomically reserve stock with optimistic locking, create Order, and return OrderDTO."""
    clean_email = customer_email.strip().lower()
    if not clean_email or not items:
        raise ValueError("customer_email and non-empty items are required")
    if any(qty <= 0 or not sku.strip() for sku, qty in items):
        raise ValueError("Every item requires non-blank sku and positive qty")

    skus = {sku.strip() for sku, _ in items}
    products = {
        p.sku: p
        for p in session.scalars(select(Product).where(Product.sku.in_(skus))).all()
    }

    order_lines: list[OrderLine] = []
    for raw_sku, qty in items:
        sku = raw_sku.strip()
        product = products.get(sku)
        if product is None:
            raise ValueError(f"Unknown SKU: {sku}")
        if product.stock < qty:
            raise InsufficientStockError(f"Insufficient stock for {sku}")
        product.stock -= qty
        order_lines.append(OrderLine(sku=sku, qty=qty))

    order = Order(customer_email=clean_email, status="RESERVED", lines=order_lines)
    session.add(order)
    try:
        session.flush()
    except StaleDataError as exc:
        raise ReservationConflictError("Optimistic lock conflict reserving order") from exc

    return OrderDTO.model_validate(order)


def cancel_order(session: Session, order_id: int) -> OrderDTO:
    """Cancel an active order, restore product stock with optimistic locking, and return OrderDTO."""
    order = session.scalars(
        select(Order).options(selectinload(Order.lines)).where(Order.id == order_id)
    ).first()
    if order is None:
        raise ValueError(f"Unknown order_id: {order_id}")
    if order.status == "CANCELLED":
        raise ValueError(f"Order {order_id} is already CANCELLED")

    skus = {line.sku for line in order.lines}
    products = {
        p.sku: p
        for p in session.scalars(select(Product).where(Product.sku.in_(skus))).all()
    }
    for line in order.lines:
        product = products.get(line.sku)
        if product is None:
            raise ValueError(f"Unknown SKU: {line.sku}")
        product.stock += line.qty

    order.status = "CANCELLED"
    try:
        session.flush()
    except StaleDataError as exc:
        raise ReservationConflictError("Optimistic lock conflict cancelling order") from exc

    return OrderDTO.model_validate(order)


def list_orders_dto(
    session: Session,
    status: str | None = None,
    limit: int = 50,
) -> list[OrderDTO]:
    """List orders + lines in <= 2 SQL queries (zero-N+1) mapped to OrderDTO."""
    stmt = select(Order).options(selectinload(Order.lines)).order_by(Order.id).limit(limit)
    if status is not None:
        stmt = stmt.where(Order.status == status)
    orders = session.scalars(stmt).all()
    return [OrderDTO.model_validate(order) for order in orders]


def get_product_dto(session: Session, sku: str) -> ProductDTO | None:
    """Fetch a Product by SKU and return ProductDTO or None."""
    product = session.scalars(select(Product).where(Product.sku == sku.strip())).first()
    if product is None:
        return None
    return ProductDTO.model_validate(product)
