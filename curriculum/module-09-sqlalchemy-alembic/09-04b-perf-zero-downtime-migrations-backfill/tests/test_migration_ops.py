from __future__ import annotations

from pathlib import Path

import pytest
from migration_ops import (
    MigrationSafetyError,
    backfill_in_batches,
    contract_schema,
    expand_schema,
    insert_v1_account,
    read_v1_plan,
    setup_v1_schema,
)
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker


def test_expand_preserves_v1_compatibility_and_backfills_in_bounded_batches(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "billing.db"
    engine = create_engine(f"sqlite:///{db_path}")
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

    setup_v1_schema(engine)
    with SessionLocal() as session:
        for i in range(7):
            insert_v1_account(session, f"user{i}@acme.io", "growth" if i % 2 == 0 else "starter")

    # Expand twice to verify idempotency while keeping plan_tier operational for v1 pods
    expand_schema(engine)
    expand_schema(engine)
    cols = {c["name"] for c in inspect(engine).get_columns("billing_accounts")}
    assert {"id", "email", "plan_tier", "tier_code"}.issubset(cols)

    # Simulate a v1 pod still reading & writing plan_tier during rollout
    with SessionLocal() as session:
        v1_id = insert_v1_account(session, "late-v1@acme.io", "enterprise")
        assert read_v1_plan(session, v1_id) == "enterprise"

    # Count transaction commits while backfilling 8 rows with batch_size=3 -> 3 batches
    commit_count = 0

    @event.listens_for(SessionLocal, "after_commit")
    def _track_commit(_session: object) -> None:
        nonlocal commit_count
        commit_count += 1

    with pytest.raises(ValueError):
        backfill_in_batches(SessionLocal, batch_size=0)

    summary = backfill_in_batches(SessionLocal, batch_size=3)
    assert summary == {"updated_rows": 8, "batches": 3}
    assert commit_count == 3

    # Re-running backfill must be a no-op
    assert backfill_in_batches(SessionLocal, batch_size=3) == {"updated_rows": 0, "batches": 0}


def test_contract_blocks_on_unbackfilled_rows_then_enforces_not_null(
    tmp_path: Path,
) -> None:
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
        tier = session.execute(
            text("SELECT tier_code FROM billing_accounts WHERE email = 'pending@acme.io'")
        ).scalar_one()
        assert tier == "PRO"
        with pytest.raises(IntegrityError):
            session.execute(
                text("INSERT INTO billing_accounts (email, tier_code) VALUES ('bad@acme.io', NULL)")
            )
            session.commit()
