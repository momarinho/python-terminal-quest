from sqlalchemy import String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Wallet(Base):
    __tablename__ = "wallets"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_name: Mapped[str] = mapped_column(String(120), default="user")
    balance_cents: Mapped[int]
    tier: Mapped[str] = mapped_column(String(32), default="standard")
    version: Mapped[int] = mapped_column(nullable=False, default=1)
    # Missing __mapper_args__ = {"version_id_col": version} disables optimistic concurrency checks.


class AuditEntry(Base):
    __tablename__ = "audit_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    wallet_id: Mapped[int]
    note: Mapped[str] = mapped_column(String(120), nullable=False)
