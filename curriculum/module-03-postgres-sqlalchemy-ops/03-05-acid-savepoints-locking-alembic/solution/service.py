from models import AuditEntry, Wallet
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError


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
    if amount_cents <= 0:
        raise ValueError("amount_cents must be positive")
    wallet = session.get(Wallet, wallet_id)
    if wallet is None:
        raise ValueError(f"Wallet {wallet_id} not found")
    wallet.balance_cents += amount_cents

    try:
        with session.begin_nested():
            session.add(AuditEntry(wallet_id=wallet_id, note=audit_note))  # type: ignore[arg-type]
            session.flush()
        return True
    except IntegrityError:
        return False


def update_wallet_stale_safe(session: Session, wallet: Wallet, delta_cents: int) -> int:
    """Apply `delta_cents` and flush, converting StaleDataError into WalletConflictError."""
    if wallet.balance_cents + delta_cents < 0:
        raise InsufficientFundsError("Insufficient wallet balance")
    wallet.balance_cents += delta_cents
    try:
        session.flush()
        return wallet.balance_cents
    except StaleDataError as exc:
        raise WalletConflictError("Concurrent modification detected on wallet") from exc


def transfer_wallets_atomic(
    session: Session,
    from_id: int,
    to_id: int,
    amount_cents: int,
) -> tuple[int, int]:
    """Atomically transfer `amount_cents` from `from_id` to `to_id` returning (src_bal, dst_bal)."""
    if amount_cents <= 0 or from_id == to_id:
        raise ValueError("Transfer requires positive amount_cents and distinct wallets")
    src = session.get(Wallet, from_id)
    dst = session.get(Wallet, to_id)
    if src is None or dst is None:
        raise ValueError("Source or destination wallet not found")
    if src.balance_cents < amount_cents:
        raise InsufficientFundsError("Insufficient funds for transfer")

    src.balance_cents -= amount_cents
    dst.balance_cents += amount_cents
    try:
        session.flush()
    except StaleDataError as exc:
        raise WalletConflictError("Concurrent modification detected during transfer") from exc
    return (src.balance_cents, dst.balance_cents)
