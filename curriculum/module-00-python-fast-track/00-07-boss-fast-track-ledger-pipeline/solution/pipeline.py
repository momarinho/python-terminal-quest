from __future__ import annotations

import csv
import io
import json
import os
import tempfile
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path
from typing import Protocol

_CENT = Decimal("0.01")


class LedgerError(RuntimeError):
    """Raised when ledger CSV ingestion encounters invalid data."""


@dataclass(frozen=True, slots=True)
class LedgerEntry:
    account: str
    amount: Decimal

    def __post_init__(self) -> None:
        if not self.account.strip():
            raise LedgerError("Account must not be blank")
        if not self.amount.is_finite() or self.amount <= 0:
            raise LedgerError(f"Amount must be positive, got {self.amount}")
        if self.amount != self.amount.quantize(_CENT, rounding=ROUND_HALF_UP):
            raise LedgerError(f"Amount must be quantized to 0.01, got {self.amount}")


class NotifierPort(Protocol):
    def notify(self, message: str) -> None: ...


def _atomic_write_json(target: Path, payload: dict[str, object]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=target.parent,
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            handle.write(json.dumps(payload, indent=2))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except BaseException:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
        raise


def run_ledger_pipeline(
    csv_text: str,
    output_path: Path,
    notifier: NotifierPort | None = None,
) -> dict[str, object]:
    """Parse ledger CSV, aggregate exact Decimal totals, write JSON atomically, and notify."""
    entries: list[LedgerEntry] = []
    totals: dict[str, Decimal] = {}
    grand_total = Decimal("0.00")

    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    for row in reader:
        account = str(row.get("account") or "").strip()
        if not account:
            raise LedgerError("Account must not be blank")
        raw_amount = row.get("amount")
        try:
            amount = Decimal(str(raw_amount)).quantize(_CENT, rounding=ROUND_HALF_UP)
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise LedgerError(f"Invalid amount: {raw_amount!r}") from exc
        if amount <= 0:
            raise LedgerError(f"Amount must be positive, got {amount}")

        entry = LedgerEntry(account=account, amount=amount)
        entries.append(entry)
        totals[account] = totals.get(account, Decimal("0.00")) + amount
        grand_total += amount

    summary: dict[str, object] = {
        "count": len(entries),
        "total": f"{grand_total:.2f}",
        "by_account": {acc: f"{totals[acc]:.2f}" for acc in sorted(totals)},
    }
    _atomic_write_json(output_path, summary)
    if notifier is not None:
        notifier.notify(f"processed={len(entries)} total={grand_total:.2f}")
    return summary
