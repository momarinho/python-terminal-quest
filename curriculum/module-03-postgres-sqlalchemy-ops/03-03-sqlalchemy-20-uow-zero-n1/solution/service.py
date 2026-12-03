from collections.abc import Iterator
from contextlib import contextmanager

from models import Customer, Order, Subscription
from schemas import CustomerDTO, OrderItemDTO, OrderSummaryDTO
from sqlalchemy import Engine, event, select
from sqlalchemy.orm import Session, joinedload, selectinload


@contextmanager
def count_queries(engine: Engine) -> Iterator[list[str]]:
    """Record SQL statements executed on `engine` via before_cursor_execute."""
    queries: list[str] = []

    def _listener(_conn: object, _cursor: object, statement: str, *_args: object) -> None:
        queries.append(statement)

    event.listen(engine, "before_cursor_execute", _listener)
    try:
        yield queries
    finally:
        event.remove(engine, "before_cursor_execute", _listener)


def register_customer_with_subscription(
    engine: Engine,
    email: str,
    name: str,
    plan: str,
) -> CustomerDTO:
    """Validate/normalize inputs, flush Customer + Subscription in one UoW, and return CustomerDTO."""
    clean_email = email.strip().lower()
    clean_name = name.strip()
    clean_plan = plan.strip().lower()
    if not clean_email or not clean_name or not clean_plan:
        raise ValueError("email, name, and plan must not be blank")

    with Session(engine) as session, session.begin():
        customer = Customer(
            email=clean_email,
            name=clean_name,
            subscriptions=[Subscription(plan=clean_plan, active=True)],
        )
        session.add(customer)
        session.flush()
        return CustomerDTO.model_validate(customer)


def get_customer_summary(engine: Engine, customer_id: int) -> CustomerDTO | None:
    """Fetch Customer + subscriptions eagerly and map to CustomerDTO (or None)."""
    with Session(engine) as session:
        stmt = (
            select(Customer)
            .options(selectinload(Customer.subscriptions))
            .where(Customer.id == customer_id)
        )
        customer = session.scalars(stmt).first()
        if customer is None:
            return None
        return CustomerDTO.model_validate(customer)


def list_orders_zero_n1(
    session: Session,
    limit: int = 25,
    min_total_qty: int = 0,
) -> list[OrderSummaryDTO]:
    """Load orders + customer + items in <= 2 queries and return filtered OrderSummaryDTOs."""
    stmt = (
        select(Order)
        .options(joinedload(Order.customer), selectinload(Order.items))
        .order_by(Order.id)
        .limit(limit)
    )
    orders = session.scalars(stmt).unique().all()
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
