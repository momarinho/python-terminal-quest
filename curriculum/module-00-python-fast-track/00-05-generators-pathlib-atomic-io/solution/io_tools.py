from __future__ import annotations

import os
import tempfile
from collections.abc import Iterable, Iterator
from decimal import Decimal, InvalidOperation
from pathlib import Path


def stream_parsed_amounts(lines: Iterable[str]) -> Iterator[tuple[str, Decimal]]:
    """Lazily yield validated (account_id, positive Decimal) pairs from CSV-like lines."""
    for raw in lines:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#") or "," not in stripped:
            continue
        account_raw, amount_raw = stripped.split(",", 1)
        account_id = account_raw.strip()
        if not account_id:
            continue
        try:
            amount = Decimal(amount_raw.strip())
        except (InvalidOperation, ValueError):
            continue
        if amount <= 0:
            continue
        yield (account_id, amount)


def atomic_write_text(target: Path, content: str) -> None:
    """Write text atomically via same-directory temp file and os.replace."""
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
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except BaseException:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
        raise
