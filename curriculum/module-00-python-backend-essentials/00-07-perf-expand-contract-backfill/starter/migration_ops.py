from __future__ import annotations

from sqlalchemy import Engine, inspect, text
from sqlalchemy.orm import Session, sessionmaker


class MigrationSafetyError(RuntimeError):
    """Raised when contracting schema before backfill verification completes."""


def setup_v1_schema(engine: Engine) -> None:
    """Create initial v1 billing_accounts table."""
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS billing_accounts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT NOT NULL UNIQUE,
                    plan_tier TEXT NOT NULL
                )
                """
            )
        )


def insert_v1_account(session: Session, email: str, plan_tier: str) -> int:
    """Simulate a v1 pod writing only (email, plan_tier)."""
    result = session.execute(
        text(
            "INSERT INTO billing_accounts (email, plan_tier) VALUES (:email, :plan_tier) RETURNING id"
        ),
        {"email": email, "plan_tier": plan_tier},
    )
    row_id = int(result.scalar_one())
    session.commit()
    return row_id


def read_v1_plan(session: Session, account_id: int) -> str:
    """Simulate a v1 pod reading plan_tier."""
    val = session.execute(
        text("SELECT plan_tier FROM billing_accounts WHERE id = :account_id"),
        {"account_id": account_id},
    ).scalar_one()
    return str(val)


def insert_v2_account(session: Session, email: str, tier_code: str) -> int:
    """Simulate a v2 pod inserting an account without dual-writing legacy plan_tier."""
    result = session.execute(
        text(
            "INSERT INTO billing_accounts (email, tier_code) VALUES (:email, :tier_code) RETURNING id"
        ),
        {"email": email, "tier_code": tier_code.upper()},
    )
    row_id = int(result.scalar_one())
    session.commit()
    return row_id


def read_v2_tier(session: Session, account_id: int) -> str:
    """Simulate a v2 pod reading only tier_code (breaks on unbackfilled v1 rows)."""
    val = session.execute(
        text("SELECT tier_code FROM billing_accounts WHERE id = :account_id"),
        {"account_id": account_id},
    ).scalar_one()
    return str(val)


def expand_schema(engine: Engine) -> None:
    """Broken big-bang migration: renames plan_tier immediately during expand."""
    cols = {c["name"] for c in inspect(engine).get_columns("billing_accounts")}
    if "tier_code" in cols and "plan_tier" not in cols:
        return
    with engine.begin() as conn:
        conn.execute(
            text("ALTER TABLE billing_accounts RENAME COLUMN plan_tier TO tier_code")
        )


def backfill_in_batches(
    session_factory: sessionmaker[Session],
    batch_size: int = 50,
) -> dict[str, int]:
    """Unbounded single-transaction update ignoring batch_size."""
    _ = batch_size
    with session_factory() as session:
        res = session.execute(
            text("UPDATE billing_accounts SET tier_code = UPPER(tier_code)")
        )
        session.commit()
        return {"updated_rows": int(res.rowcount or 0), "batches": 1}


def contract_schema(engine: Engine, session_factory: sessionmaker[Session]) -> None:
    """Unsafe contraction: skips null verification and leaves legacy column intact."""
    _ = (engine, session_factory)
