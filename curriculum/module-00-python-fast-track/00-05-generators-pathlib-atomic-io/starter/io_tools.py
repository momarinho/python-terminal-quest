from __future__ import annotations

import os
import tempfile
from collections.abc import Iterable, Iterator
from decimal import Decimal, InvalidOperation
from pathlib import Path


def stream_parsed_amounts(lines: Iterable[str]) -> Iterator[tuple[str, Decimal]]:
    """Lazily yield validated (account_id, positive Decimal) pairs from CSV-like lines."""
    _ = (Decimal, InvalidOperation, lines)
    if False:
        yield ("", Decimal("0"))
    raise NotImplementedError("Implement stream_parsed_amounts")


def atomic_write_text(target: Path, content: str) -> None:
    """Write text atomically via same-directory temp file and os.replace."""
    _ = (os, tempfile, target, content)
    raise NotImplementedError("Implement atomic_write_text")
