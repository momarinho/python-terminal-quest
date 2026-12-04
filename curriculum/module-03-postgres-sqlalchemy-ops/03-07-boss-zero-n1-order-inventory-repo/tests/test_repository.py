import pytest
from models import Base, Product
from repository import (
    InsufficientStockError,
    ReservationConflictError,
    cancel_order,
    get_product_dto,
    list_orders_dto,
    reserve_order,
)
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session


def test_reserve_orders_and_zero_n1_listing_budget() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session, session.begin():
        session.add_all([Product(sku="KB-1", stock=100), Product(sku="MS-2", stock=100)])

    with Session(engine) as session, session.begin():
        for i in range(25):
            dto = reserve_order(session, f"  User{i}@Acme.DEV ", [("KB-1", 1), ("MS-2", 2)])
            assert dto.status == "RESERVED"
            assert dto.customer_email == f"user{i}@acme.dev"

    queries: list[str] = []

    def _counter(_c: object, _cur: object, stmt: str, *_args: object) -> None:
        queries.append(stmt)

    event.listen(engine, "before_cursor_execute", _counter)
    try:
        with Session(engine) as session:
            orders = list_orders_dto(session, status="RESERVED", limit=25)
    finally:
        event.remove(engine, "before_cursor_execute", _counter)

    assert len(orders) == 25
    assert len(orders[0].lines) == 2
    assert len(queries) <= 2, f"Expected <= 2 queries, got {len(queries)}"


def test_partial_failure_prevents_oversell_and_rolls_back() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session, session.begin():
        session.add_all([Product(sku="SKU-A", stock=5), Product(sku="SKU-B", stock=1)])

    with Session(engine) as session:
        with pytest.raises(InsufficientStockError):
            reserve_order(session, "buyer@acme.dev", [("SKU-A", 4), ("SKU-B", 2)])
        session.rollback()

    with Session(engine) as session:
        sku_a = get_product_dto(session, "SKU-A")
        assert sku_a is not None and sku_a.stock == 5 and sku_a.version == 1
        assert list_orders_dto(session) == []


def test_optimistic_locking_conflict_and_cancel_order_restores_stock() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session, session.begin():
        session.add(Product(sku="GPU-1", stock=2))

    s_a = Session(engine)
    s_b = Session(engine)
    try:
        p_a = s_a.scalars(select(Product).where(Product.sku == "GPU-1")).one()
        p_b = s_b.scalars(select(Product).where(Product.sku == "GPU-1")).one()
        assert p_a.stock == 2 and p_b.stock == 2

        reserved = reserve_order(s_a, "first@b.dev", [("GPU-1", 1)])
        s_a.commit()

        with pytest.raises(ReservationConflictError):
            reserve_order(s_b, "second@b.dev", [("GPU-1", 1)])
        s_b.rollback()
    finally:
        s_a.close()
        s_b.close()

    with Session(engine) as session, session.begin():
        cancelled = cancel_order(session, reserved.id)
        assert cancelled.status == "CANCELLED"
        gpu = get_product_dto(session, "GPU-1")
        assert gpu is not None and gpu.stock == 2 and gpu.version == 3

    with Session(engine) as session, pytest.raises(ValueError):
        cancel_order(session, reserved.id)


def test_reserve_and_cancel_order_enforce_query_count_budgets() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    items = [(f"BATCH-{i}", 1) for i in range(1, 7)]
    with Session(engine) as session, session.begin():
        session.add_all([Product(sku=sku, stock=10) for sku, _ in items])

    reserve_queries: list[str] = []

    def _track_reserve(_c: object, _cur: object, stmt: str, *_args: object) -> None:
        reserve_queries.append(stmt)

    with Session(engine) as session, session.begin():
        event.listen(engine, "before_cursor_execute", _track_reserve)
        try:
            reserved = reserve_order(session, "budget@acme.dev", items)
        finally:
            event.remove(engine, "before_cursor_execute", _track_reserve)

    reserve_selects = [q for q in reserve_queries if q.lstrip().upper().startswith("SELECT")]
    assert len(reserve_selects) <= 1, (
        f"Expected <= 1 SELECT in reserve_order, got {len(reserve_selects)}"
    )
    assert len(reserve_queries) <= 2 + 2 * len(items), (
        f"Expected <= {2 + 2 * len(items)} total statements in reserve_order, got {len(reserve_queries)}"
    )

    cancel_queries: list[str] = []

    def _track_cancel(_c: object, _cur: object, stmt: str, *_args: object) -> None:
        cancel_queries.append(stmt)

    with Session(engine) as session, session.begin():
        event.listen(engine, "before_cursor_execute", _track_cancel)
        try:
            cancelled = cancel_order(session, reserved.id)
        finally:
            event.remove(engine, "before_cursor_execute", _track_cancel)

    assert cancelled.status == "CANCELLED"
    cancel_selects = [q for q in cancel_queries if q.lstrip().upper().startswith("SELECT")]
    assert len(cancel_selects) <= 3, (
        f"Expected <= 3 SELECTs in cancel_order, got {len(cancel_selects)}"
    )
    assert len(cancel_queries) <= 4 + len(items), (
        f"Expected <= {4 + len(items)} total statements in cancel_order, got {len(cancel_queries)}"
    )
