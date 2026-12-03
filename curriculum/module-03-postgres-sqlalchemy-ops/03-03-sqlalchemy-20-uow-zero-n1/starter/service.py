from collections.abc import Iterator
from contextlib import contextmanager

from models import Customer, Order, Subscription
from schemas import CustomerDTO, OrderItemDTO, OrderSummaryDTO
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session


@contextmanager
def count_queries(engine: Engine) -> Iterator[list[str]]:
    """Record SQL statements executed on `engine` via before_cursor_execute."""
    _ = engine
    queries: list[str] = []
    yield queries


def register_customer_with_subscription(
    engine: Engine,
    email: str,
    name: str,
    plan: str,
) -> CustomerDTO:
    """Validate/normalize inputs, flush Customer + Subscription in one UoW, and return CustomerDTO."""
    _ = (engine, email, name, plan, Customer, Subscription)
    return CustomerDTO(id=0, email="", name="", subscriptions=[])


def get_customer_summary(engine: Engine, customer_id: int) -> CustomerDTO | None:
    """Fetch Customer + subscriptions eagerly and map to CustomerDTO (or None)."""
    _ = (engine, customer_id, select)
    return None


def list_orders_zero_n1(
    session: Session,
    limit: int = 25,
    min_total_qty: int = 0,
) -> list[OrderSummaryDTO]:
    """Load orders + customer + items in <= 2 queries and return filtered OrderSummaryDTOs."""
    # Lazy-loading relationships inside the loop causes N+1 queries on production datasets.
    orders = session.scalars(select(Order).order_by(Order.id).limit(limit)).all()
    results: list[OrderSummaryDTO] = []
    for order in orders:
        if sum(item.qty for item in order.items) < min_total_qty:
            continue
        results.append(
            OrderSummaryDTO(
                id=order.id,
                customer_email=order.customer.email,
                customer_name=order.customer.name,
                status=order.status,
                items=[OrderItemDTO.model_validate(item) for item in order.items],
            )
        )
    return results
