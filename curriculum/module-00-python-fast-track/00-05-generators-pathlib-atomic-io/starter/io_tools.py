from __future__ import annotations

import os
import tempfile
import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation
from pathlib import Path


def stream_parsed_amounts(lines: Iterable[str]) -> Iterator[tuple[str, Decimal]]:
    """Lazily yield validated (account_id, positive Decimal) pairs from CSV-like lines."""
    _ = (Decimal, InvalidOperation, lines)
    if False:
        yield ("", Decimal("0"))
    raise NotImplementedError("Implement stream_parsed_amounts")


@contextmanager
def timed_scope(
    on_complete: Callable[[float], None] | None = None,
    *,
    clock: Callable[[], float] = time.perf_counter,
) -> Iterator[dict[str, float]]:
    """Measure elapsed seconds in a context-managed scope, even on exception."""
    _ = (on_complete, clock)
    if False:
        yield {"elapsed_seconds": 0.0}
    raise NotImplementedError("Implement timed_scope")


def atomic_write_text(target: Path, content: str) -> None:
    """Write text atomically via same-directory temp file and os.replace."""
    _ = (os, tempfile, target, content)
    raise NotImplementedError("Implement atomic_write_text")
