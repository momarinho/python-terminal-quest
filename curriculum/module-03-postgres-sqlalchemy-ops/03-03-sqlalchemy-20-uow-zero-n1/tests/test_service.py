import pytest
from models import Base, Customer, Order, OrderItem
from schemas import CustomerDTO, OrderSummaryDTO
from service import (
    count_queries,
    get_customer_summary,
    list_orders_zero_n1,
    register_customer_with_subscription,
)
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session


def test_register_and_get_customer_returns_detached_safe_dto() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    dto = register_customer_with_subscription(engine, "  Ana@Acme.DEV ", "Ana Silva", " Pro ")
    assert isinstance(dto, CustomerDTO)
    assert dto.id > 0
    assert dto.email == "ana@acme.dev"
    assert dto.name == "Ana Silva"
    assert len(dto.subscriptions) == 1
    assert dto.subscriptions[0].plan == "pro"
    assert dto.subscriptions[0].active is True

    fetched = get_customer_summary(engine, dto.id)
    assert fetched == dto
    assert get_customer_summary(engine, 9999) is None

    with pytest.raises(ValueError):
        register_customer_with_subscription(engine, "   ", "Ana", "pro")


def test_list_orders_zero_n1_enforces_query_budget_and_filter() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session, session.begin():
        for i in range(1, 26):
            cust = Customer(email=f"buyer{i}@acme.dev", name=f"Buyer-{i}")
            order = Order(
                customer=cust,
                status="CONFIRMED",
                items=[
                    OrderItem(sku=f"SKU-{i}-A", qty=1),
                    OrderItem(sku=f"SKU-{i}-B", qty=i % 3 + 1),
                ],
            )
            session.add(order)

    # Independent engine listener ensures count_queries cannot be spoofed
    actual_queries: list[str] = []

    def _track(_c: object, _cur: object, stmt: str, *_args: object) -> None:
        actual_queries.append(stmt)

    event.listen(engine, "before_cursor_execute", _track)
    try:
        with count_queries(engine) as recorded, Session(engine) as session:
            all_orders = list_orders_zero_n1(session, limit=25)
            assert len(recorded) >= 1
    finally:
        event.remove(engine, "before_cursor_execute", _track)

    assert len(all_orders) == 25
    assert isinstance(all_orders[0], OrderSummaryDTO)
    assert all_orders[0].customer_name == "Buyer-1"
    assert [it.sku for it in all_orders[0].items] == ["SKU-1-A", "SKU-1-B"]
    assert len(actual_queries) <= 2, f"Expected <= 2 queries (Zero-N+1), got {len(actual_queries)}"
    assert len(recorded) == len(actual_queries)

    with count_queries(engine) as filtered_queries, Session(engine) as session:
        heavy = list_orders_zero_n1(session, limit=25, min_total_qty=4)
        assert len(filtered_queries) <= 2

    assert len(heavy) > 0
    assert all(sum(it.qty for it in o.items) >= 4 for o in heavy)
