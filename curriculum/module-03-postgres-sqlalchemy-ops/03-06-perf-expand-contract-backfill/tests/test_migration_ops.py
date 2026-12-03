from __future__ import annotations

from pathlib import Path

import pytest
from migration_ops import (
    MigrationSafetyError,
    backfill_in_batches,
    contract_schema,
    expand_schema,
    insert_v1_account,
    insert_v2_account,
    read_v1_plan,
    read_v2_tier,
    setup_v1_schema,
)
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker


def test_expand_v1_v2_coexistence_and_bounded_sql_backfill(tmp_path: Path) -> None:
    db_path = tmp_path / "billing.db"
    engine = create_engine(f"sqlite:///{db_path}")
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

    setup_v1_schema(engine)
    with SessionLocal() as session:
        for i in range(7):
            insert_v1_account(session, f"user{i}@acme.io", "growth" if i % 2 == 0 else "starter")

    # Idempotent expand keeps plan_tier operational for v1 pods
    expand_schema(engine)
    expand_schema(engine)
    cols = {c["name"] for c in inspect(engine).get_columns("billing_accounts")}
    assert {"id", "email", "plan_tier", "tier_code"}.issubset(cols)

    # Pod v1 & pod v2 coexist seamlessly during rolling deployment
    with SessionLocal() as session:
        v1_id = insert_v1_account(session, "late-v1@acme.io", "enterprise")
        assert read_v1_plan(session, v1_id) == "enterprise"
        assert read_v2_tier(session, v1_id) == "ENTERPRISE"

        v2_id = insert_v2_account(session, "new-v2@acme.io", "scale")
        assert read_v2_tier(session, v2_id) == "SCALE"
        assert read_v1_plan(session, v2_id) == "scale"

    # Track both commit boundaries and SQL statements during backfill of 8 pending rows (batch_size=3 -> 3 batches)
    commit_count = 0
    sql_statements: list[str] = []

    def _track_commit(_session: object) -> None:
        nonlocal commit_count
        commit_count += 1

    def _track_sql(_conn: object, _cur: object, stmt: str, *_args: object) -> None:
        sql_statements.append(stmt)

    event.listen(SessionLocal, "after_commit", _track_commit)
    event.listen(engine, "before_cursor_execute", _track_sql)
    try:
        with pytest.raises(ValueError):
            backfill_in_batches(SessionLocal, batch_size=0)

        summary = backfill_in_batches(SessionLocal, batch_size=3)
    finally:
        event.remove(SessionLocal, "after_commit", _track_commit)
        event.remove(engine, "before_cursor_execute", _track_sql)

    assert summary == {"updated_rows": 8, "batches": 3}
    assert commit_count == 3
    assert len(sql_statements) <= 2 * summary["batches"] + 1
    assert any("LIMIT" in stmt.upper() for stmt in sql_statements)
    assert backfill_in_batches(SessionLocal, batch_size=3) == {"updated_rows": 0, "batches": 0}


def test_contract_blocks_on_unbackfilled_rows_then_enforces_not_null(tmp_path: Path) -> None:
    db_path = tmp_path / "contract.db"
    engine = create_engine(f"sqlite:///{db_path}")
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

    setup_v1_schema(engine)
    expand_schema(engine)
    with SessionLocal() as session:
        insert_v1_account(session, "pending@acme.io", "pro")

    with pytest.raises(MigrationSafetyError):
        contract_schema(engine, SessionLocal)

    backfill_in_batches(SessionLocal, batch_size=2)
    contract_schema(engine, SessionLocal)
    cols = {c["name"] for c in inspect(engine).get_columns("billing_accounts")}
    assert cols == {"id", "email", "tier_code"}

    with SessionLocal() as session:
        assert read_v2_tier(session, 1) == "PRO"
        v2_post_id = insert_v2_account(session, "post@acme.io", "team")
        assert read_v2_tier(session, v2_post_id) == "TEAM"
        with pytest.raises(IntegrityError):
            session.execute(
                text("INSERT INTO billing_accounts (email, tier_code) VALUES ('bad@acme.io', NULL)")
            )
            session.commit()
