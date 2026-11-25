from collections.abc import Iterable, Iterator
from pathlib import Path

from patterns import redact_line


def iter_redacted_lines(lines: Iterable[str]) -> Iterator[tuple[str, dict[str, int]]]:
    """Lazily yield (redacted_line, counts) for each input line."""
    # TODO: yield lazily using redact_line
    _ = redact_line
    if False:  # TODO: replace placeholder with yield
        yield "", {}


def redact_log_file(src: Path, dest: Path, stats_dest: Path) -> dict[str, int]:
    """Ensure parent dirs exist, stream-redact `src` -> `dest`, atomically write JSON stats to `stats_dest`, return stats."""
    # TODO: call mkdir(parents=True, exist_ok=True) on outputs, stream line-by-line, accumulate totals, atomic JSON write
    return {"lines": 0, "emails": 0, "cpfs": 0, "bearers": 0}
