from models import Customer, Subscription
from schemas import CustomerDTO
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session, selectinload


def register_customer_with_subscription(
    engine: Engine,
    email: str,
    plan: str,
) -> CustomerDTO:
    """Validate/normalize (.strip().lower()) email & plan, flush Customer+Subscription in one UoW, return CustomerDTO."""
    # TODO: strip+lower & reject blank email/plan (ValueError), Session(engine)+begin(), add Customer, session.flush(), model_validate
    _ = (Session, select, selectinload, Customer, Subscription, email, plan)
    return CustomerDTO(id=0, email="", subscriptions=[])


def get_customer_summary(engine: Engine, customer_id: int) -> CustomerDTO | None:
    """Fetch Customer + subscriptions eagerly and map to CustomerDTO (or None)."""
    # TODO: select(Customer).options(selectinload(Customer.subscriptions)).where(Customer.id == customer_id)
    return None
