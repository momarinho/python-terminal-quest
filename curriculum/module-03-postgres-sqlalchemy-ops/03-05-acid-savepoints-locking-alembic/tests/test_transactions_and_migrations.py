from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from models import AuditEntry, Base, Wallet
from service import (
    InsufficientFundsError,
    WalletConflictError,
    credit_with_optional_audit,
    transfer_wallets_atomic,
    update_wallet_stale_safe,
)
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session


def _alembic_cfg(db_path: Path) -> Config:
    migrations_dir = Path(__file__).resolve().parents[1] / "migrations"
    cfg = Config()
    cfg.set_main_option("script_location", str(migrations_dir))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")
    return cfg


def test_savepoint_isolates_audit_failure_and_preserves_credit() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session, session.begin():
        session.add(Wallet(id=1, owner_name="ana", balance_cents=1000))

    with Session(engine) as session, session.begin():
        assert credit_with_optional_audit(session, 1, 500, audit_note=None) is False
        assert credit_with_optional_audit(session, 1, 250, audit_note="manual topup") is True

    with Session(engine) as session:
        wallet = session.get(Wallet, 1)
        assert wallet is not None and wallet.balance_cents == 1750
        entries = session.scalars(select(AuditEntry)).all()
        assert len(entries) == 1
        assert entries[0].note == "manual topup"


def test_atomic_transfer_and_optimistic_locking() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session, session.begin():
        session.add_all(
            [
                Wallet(id=1, owner_name="alice", balance_cents=1000),
                Wallet(id=2, owner_name="bob", balance_cents=200),
            ]
        )

    with Session(engine) as session:
        with pytest.raises(InsufficientFundsError):
            transfer_wallets_atomic(session, 1, 2, 5000)
        session.rollback()

    with Session(engine) as session, session.begin():
        assert transfer_wallets_atomic(session, 1, 2, 300) == (700, 500)

    s1 = Session(engine)
    s2 = Session(engine)
    try:
        w1 = s1.get(Wallet, 1)
        w2 = s2.get(Wallet, 1)
        assert w1 is not None and w2 is not None
        assert update_wallet_stale_safe(s1, w1, 100) == 800
        s1.commit()

        with pytest.raises(WalletConflictError):
            update_wallet_stale_safe(s2, w2, 50)
    finally:
        s1.close()
        s2.close()


def test_alembic_upgrade_backfill_and_downgrade(tmp_path: Path) -> None:
    db_path = tmp_path / "wallets.db"
    cfg = _alembic_cfg(db_path)

    command.upgrade(cfg, "0001")
    engine = create_engine(f"sqlite:///{db_path}")
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO wallets (id, owner_name, balance_cents, version) VALUES "
                "(1, 'vip-acme', 9000, 1), (2, 'std-beta', 1200, 1)"
            )
        )

    command.upgrade(cfg, "head")
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT id, tier FROM wallets ORDER BY id")
        ).fetchall()
        assert rows == [(1, "vip"), (2, "standard")]
        indexes = {idx["name"] for idx in inspect(conn).get_indexes("wallets")}
        assert "idx_wallets_tier_owner" in indexes

    command.downgrade(cfg, "0001")
    with engine.connect() as conn:
        cols = {col["name"] for col in inspect(conn).get_columns("wallets")}
        indexes = {idx["name"] for idx in inspect(conn).get_indexes("wallets")}
        assert cols == {"id", "owner_name", "balance_cents", "version"}
        assert "idx_wallets_tier_owner" not in indexes
