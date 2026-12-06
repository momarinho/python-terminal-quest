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
    """Simulate a v2 pod dual-writing plan_tier and tier_code during rollout."""
    clean_tier = tier_code.strip().upper()
    cols = {c["name"] for c in inspect(session.get_bind()).get_columns("billing_accounts")}
    if "plan_tier" in cols:
        result = session.execute(
            text(
                """
                INSERT INTO billing_accounts (email, plan_tier, tier_code)
                VALUES (:email, :plan_tier, :tier_code)
                RETURNING id
                """
            ),
            {
                "email": email,
                "plan_tier": clean_tier.lower(),
                "tier_code": clean_tier,
            },
        )
    else:
        result = session.execute(
            text(
                "INSERT INTO billing_accounts (email, tier_code) VALUES (:email, :tier_code) RETURNING id"
            ),
            {"email": email, "tier_code": clean_tier},
        )
    row_id = int(result.scalar_one())
    session.commit()
    return row_id


def read_v2_tier(session: Session, account_id: int) -> str:
    """Simulate a v2 pod reading tier_code with COALESCE fallback to plan_tier pre-contraction."""
    cols = {c["name"] for c in inspect(session.get_bind()).get_columns("billing_accounts")}
    if "plan_tier" in cols:
        val = session.execute(
            text(
                "SELECT COALESCE(tier_code, UPPER(plan_tier)) FROM billing_accounts WHERE id = :account_id"
            ),
            {"account_id": account_id},
        ).scalar_one()
    else:
        val = session.execute(
            text("SELECT tier_code FROM billing_accounts WHERE id = :account_id"),
            {"account_id": account_id},
        ).scalar_one()
    return str(val)


def expand_schema(engine: Engine) -> None:
    """Add nullable tier_code alongside plan_tier so v1 and v2 pods coexist safely."""
    cols = {c["name"] for c in inspect(engine).get_columns("billing_accounts")}
    if "tier_code" in cols:
        return
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE billing_accounts ADD COLUMN tier_code TEXT"))


def backfill_in_batches(
    session_factory: sessionmaker[Session],
    batch_size: int = 50,
) -> dict[str, int]:
    """Backfill tier_code from plan_tier in bounded, committed transactions."""
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")

    total_updated = 0
    batches = 0

    while True:
        with session_factory() as session:
            rows = session.execute(
                text(
                    """
                    SELECT id, plan_tier
                    FROM billing_accounts
                    WHERE tier_code IS NULL
                    ORDER BY id
                    LIMIT :limit
                    """
                ),
                {"limit": batch_size},
            ).all()

            if not rows:
                break

            params = [
                {"row_id": int(row_id), "tier_code": str(plan_tier).upper()}
                for row_id, plan_tier in rows
            ]
            session.execute(
                text(
                    "UPDATE billing_accounts SET tier_code = :tier_code WHERE id = :row_id"
                ),
                params,
            )
            session.commit()
            total_updated += len(rows)
            batches += 1

    return {"updated_rows": total_updated, "batches": batches}


def contract_schema(engine: Engine, session_factory: sessionmaker[Session]) -> None:
    """Verify zero remaining NULL rows, then drop legacy plan_tier and enforce NOT NULL."""
    with session_factory() as session:
        remaining_nulls = int(
            session.execute(
                text("SELECT COUNT(*) FROM billing_accounts WHERE tier_code IS NULL")
            ).scalar_one()
        )
    if remaining_nulls > 0:
        raise MigrationSafetyError(
            f"Cannot contract schema: {remaining_nulls} row(s) still have NULL tier_code"
        )

    cols = {c["name"] for c in inspect(engine).get_columns("billing_accounts")}
    if "plan_tier" not in cols:
        return

    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE billing_accounts_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT NOT NULL UNIQUE,
                    tier_code TEXT NOT NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO billing_accounts_new (id, email, tier_code)
                SELECT id, email, tier_code FROM billing_accounts
                """
            )
        )
        conn.execute(text("DROP TABLE billing_accounts"))
        conn.execute(text("ALTER TABLE billing_accounts_new RENAME TO billing_accounts"))
