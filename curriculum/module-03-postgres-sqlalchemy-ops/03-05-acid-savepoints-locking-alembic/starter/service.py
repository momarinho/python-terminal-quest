from models import AuditEntry, Wallet
from sqlalchemy.orm import Session


class WalletConflictError(Exception):
    """Raised when optimistic version check fails."""


class InsufficientFundsError(Exception):
    """Raised when balance would become negative."""


def credit_with_optional_audit(
    session: Session,
    wallet_id: int,
    amount_cents: int,
    audit_note: str | None,
) -> bool:
    """Credit wallet in outer transaction and save optional AuditEntry inside a SAVEPOINT."""
    _ = (session, wallet_id, amount_cents, audit_note, Wallet, AuditEntry)
    return False


def update_wallet_stale_safe(session: Session, wallet: Wallet, delta_cents: int) -> int:
    """Apply `delta_cents` and flush, converting StaleDataError into WalletConflictError."""
    _ = (session, wallet, delta_cents)
    return 0


def transfer_wallets_atomic(
    session: Session,
    from_id: int,
    to_id: int,
    amount_cents: int,
) -> tuple[int, int]:
    """Atomically transfer `amount_cents` from `from_id` to `to_id` returning (src_bal, dst_bal)."""
    _ = (session, from_id, to_id, amount_cents)
    return (0, 0)
