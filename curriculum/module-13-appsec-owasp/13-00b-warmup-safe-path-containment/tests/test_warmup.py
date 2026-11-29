from pathlib import Path

import pytest
from warmup import resolve_confined_path


def test_resolve_confined_path_allows_nested_relative(tmp_path: Path) -> None:
    target = resolve_confined_path(tmp_path, "reports/2026/summary.txt")
    assert target == (tmp_path.resolve() / "reports" / "2026" / "summary.txt")


def test_resolve_confined_path_blocks_escapes_and_null_bytes(tmp_path: Path) -> None:
    for bad in ("../outside.txt", "a/../../secret.txt", "/etc/passwd", "bad\x00.txt", ".", "   "):
        with pytest.raises(ValueError):
            resolve_confined_path(tmp_path, bad)
