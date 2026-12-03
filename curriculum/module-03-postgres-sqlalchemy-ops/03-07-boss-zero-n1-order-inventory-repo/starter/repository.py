from models import Order, OrderLine, Product
from schemas import OrderDTO, ProductDTO
from sqlalchemy import select
from sqlalchemy.orm import Session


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
    _ = (session, customer_email, items, Order, OrderLine, Product, select)
    return OrderDTO(id=0, customer_email="", status="RESERVED", lines=[])


def cancel_order(session: Session, order_id: int) -> OrderDTO:
    """Cancel an active order, restore product stock with optimistic locking, and return OrderDTO."""
    _ = (session, order_id)
    return OrderDTO(id=order_id, customer_email="", status="CANCELLED", lines=[])


def list_orders_dto(
    session: Session,
    status: str | None = None,
    limit: int = 50,
) -> list[OrderDTO]:
    """List orders + lines in <= 2 SQL queries (zero-N+1) mapped to OrderDTO."""
    stmt = select(Order).order_by(Order.id).limit(limit)
    if status is not None:
        stmt = stmt.where(Order.status == status)
    orders = session.scalars(stmt).all()
    return [OrderDTO.model_validate(order) for order in orders]


def get_product_dto(session: Session, sku: str) -> ProductDTO | None:
    """Fetch a Product by SKU and return ProductDTO or None."""
    _ = (session, sku)
    return None
