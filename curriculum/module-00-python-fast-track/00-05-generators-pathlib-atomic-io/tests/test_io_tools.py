import inspect
from decimal import Decimal
from pathlib import Path

from io_tools import atomic_write_text, stream_parsed_amounts


def test_stream_parsed_amounts_is_lazy_generator() -> None:
    assert inspect.isgeneratorfunction(stream_parsed_amounts)
    lines = iter(
        [
            "",
            "# header comment",
            "acme, 12.50",
            " , 10.00",
            "beta, not-a-num",
            "gamma, -5.00",
            "delta, 0.75",
        ]
    )
    gen = stream_parsed_amounts(lines)
    assert next(gen) == ("acme", Decimal("12.50"))
    assert list(gen) == [("delta", Decimal("0.75"))]


def test_atomic_write_text_replaces_cleanly_and_leaves_no_tmp(tmp_path: Path) -> None:
    target = tmp_path / "nested" / "state.json"
    atomic_write_text(target, '{"v": 1}')
    assert target.read_text(encoding="utf-8") == '{"v": 1}'

    atomic_write_text(target, '{"v": 2}')
    assert target.read_text(encoding="utf-8") == '{"v": 2}'
    leftover = [p for p in target.parent.iterdir() if p.name != "state.json"]
    assert leftover == []
