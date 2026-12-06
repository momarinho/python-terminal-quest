import inspect
import os
from decimal import Decimal
from pathlib import Path

import pytest
from io_tools import atomic_write_text, stream_parsed_amounts, timed_scope


def test_stream_parsed_amounts_is_lazy_generator() -> None:
    assert inspect.isgeneratorfunction(stream_parsed_amounts)
    lines = iter(
        [
            "",
            "# header comment",
            "malformed_without_comma",
            "acme, 12.50",
            " , 10.00",
            "beta, not-a-num",
            "zero, 0.00",
            "gamma, -5.00",
            "delta, 0.75",
        ]
    )
    gen = stream_parsed_amounts(lines)
    assert next(gen) == ("acme", Decimal("12.50"))
    assert list(gen) == [("delta", Decimal("0.75"))]


def test_timed_scope_records_elapsed_and_invokes_callback_on_success_and_error() -> None:
    ticks = iter([10.0, 10.25, 20.0, 20.5])
    recorded: list[float] = []

    with timed_scope(on_complete=recorded.append, clock=lambda: next(ticks)) as metrics:
        assert metrics["elapsed_seconds"] == 0.0

    assert metrics["elapsed_seconds"] == pytest.approx(0.25)
    assert recorded == [pytest.approx(0.25)]

    with (
        pytest.raises(RuntimeError, match="boom"),
        timed_scope(on_complete=recorded.append, clock=lambda: next(ticks)) as err_metrics,
    ):
        raise RuntimeError("boom")

    assert err_metrics["elapsed_seconds"] == pytest.approx(0.5)
    assert len(recorded) == 2
    assert recorded[1] == pytest.approx(0.5)


def test_timed_scope_defaults_clamps_negative_delta_and_isolates_metrics() -> None:
    ticks = iter([10.0, 9.5, 30.0, 31.25])

    cm = timed_scope(clock=lambda: next(ticks))
    assert hasattr(cm, "__enter__") and hasattr(cm, "__exit__")
    with cm as first_metrics:
        assert first_metrics["elapsed_seconds"] == 0.0
    assert first_metrics["elapsed_seconds"] == 0.0

    with timed_scope(clock=lambda: next(ticks)) as second_metrics:
        assert second_metrics is not first_metrics
        assert second_metrics["elapsed_seconds"] == 0.0
    assert second_metrics["elapsed_seconds"] == pytest.approx(1.25)
    assert first_metrics["elapsed_seconds"] == 0.0


def test_atomic_write_text_replaces_cleanly_and_leaves_no_tmp(tmp_path: Path) -> None:
    target = tmp_path / "nested" / "state.json"
    atomic_write_text(target, '{"v": 1}')
    assert target.read_text(encoding="utf-8") == '{"v": 1}'

    atomic_write_text(target, '{"v": 2}')
    assert target.read_text(encoding="utf-8") == '{"v": 2}'
    leftover = [p for p in target.parent.iterdir() if p.name != "state.json"]
    assert leftover == []


def test_atomic_write_text_cleans_up_orphan_tmp_on_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "nested" / "state.json"
    atomic_write_text(target, '{"v": 1}')

    observed_tmp: list[Path] = []

    def fail_replace(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
        src_path = Path(src)
        observed_tmp.append(src_path)
        assert src_path.parent == target.parent
        assert src_path.exists()
        raise OSError("simulated replace failure")

    monkeypatch.setattr(os, "replace", fail_replace)

    with pytest.raises(OSError, match="simulated replace failure"):
        atomic_write_text(target, '{"v": 2}')

    assert len(observed_tmp) == 1
    assert not observed_tmp[0].exists()
    assert target.read_text(encoding="utf-8") == '{"v": 1}'
    assert [p.name for p in target.parent.iterdir()] == ["state.json"]
