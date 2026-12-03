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


class LedgerError(RuntimeError):
    """Raised when ledger CSV ingestion encounters invalid data."""


@dataclass(frozen=True, slots=True)
class LedgerEntry:
    account: str
    amount: Decimal


class NotifierPort(Protocol):
    def notify(self, message: str) -> None: ...


def run_ledger_pipeline(
    csv_text: str,
    output_path: Path,
    notifier: NotifierPort | None = None,
) -> dict[str, object]:
    """Parse ledger CSV, aggregate exact Decimal totals, write JSON atomically, and notify."""
    _ = (
        csv,
        io,
        json,
        os,
        tempfile,
        ROUND_HALF_UP,
        InvalidOperation,
        csv_text,
        output_path,
        notifier,
    )
    raise NotImplementedError("Implement run_ledger_pipeline")
