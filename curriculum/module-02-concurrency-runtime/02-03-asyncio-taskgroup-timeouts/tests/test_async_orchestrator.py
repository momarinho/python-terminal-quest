import asyncio

import pytest
from async_orchestrator import (
    run_classified_taskgroup,
    run_resilient_batch,
    run_strict_taskgroup,
)


def test_run_strict_taskgroup_runs_concurrently_and_times_out() -> None:
    async def fast(n: int) -> int:
        await asyncio.sleep(0.02)
        return n * 2

    res = asyncio.run(run_strict_taskgroup([lambda i=i: fast(i) for i in range(4)], 1.0))
    assert res == [0, 2, 4, 6]
    assert asyncio.run(run_strict_taskgroup([], 1.0)) == []

    with pytest.raises(ValueError):
        asyncio.run(run_strict_taskgroup([], 0.0))

    async def slow() -> int:
        await asyncio.sleep(0.5)
        return 1

    with pytest.raises(TimeoutError):
        asyncio.run(run_strict_taskgroup([slow], 0.03))


def test_run_strict_taskgroup_raises_exception_group_and_cancels_siblings() -> None:
    async def _run() -> bool:
        sibling_started = asyncio.Event()
        sibling_cancelled = False

        async def failing_task() -> int:
            await sibling_started.wait()
            raise ValueError("bad item")

        async def slow_sibling() -> int:
            nonlocal sibling_cancelled
            sibling_started.set()
            try:
                await asyncio.sleep(0.5)
                return 42
            except asyncio.CancelledError:
                sibling_cancelled = True
                raise

        with pytest.raises(ExceptionGroup) as exc_info:
            await run_strict_taskgroup([failing_task, slow_sibling], overall_timeout=1.0)

        assert any(
            isinstance(exc, ValueError) and str(exc) == "bad item"
            for exc in exc_info.value.exceptions
        )
        return sibling_cancelled

    assert asyncio.run(_run()) is True


def test_run_resilient_batch_isolates_timeouts_and_exceptions() -> None:
    async def ok_task() -> str:
        await asyncio.sleep(0.01)
        return "ready"

    async def slow_task() -> str:
        await asyncio.sleep(0.5)
        return "late"

    async def bad_task() -> str:
        raise RuntimeError("boom")

    out = asyncio.run(run_resilient_batch([ok_task, slow_task, bad_task], per_task_timeout=0.04))
    assert out == [
        {"ok": "ready", "error": None},
        {"ok": None, "error": "timeout"},
        {"ok": None, "error": "boom"},
    ]
    assert asyncio.run(run_resilient_batch([], per_task_timeout=0.1)) == []
    with pytest.raises(ValueError):
        asyncio.run(run_resilient_batch([], per_task_timeout=-0.1))


def test_run_classified_taskgroup_uses_except_star_and_propagates_unhandled() -> None:
    async def ok_a() -> int:
        await asyncio.sleep(0.01)
        return 10

    async def ok_b() -> int:
        await asyncio.sleep(0.01)
        return 20

    assert asyncio.run(run_classified_taskgroup([])) == {
        "results": [],
        "value_errors": [],
        "timeouts": 0,
    }
    assert asyncio.run(run_classified_taskgroup([ok_a, ok_b])) == {
        "results": [10, 20],
        "value_errors": [],
        "timeouts": 0,
    }

    async def bad_val_1() -> int:
        raise ValueError("invalid port")

    async def bad_val_2() -> int:
        raise ValueError("missing host")

    async def bad_timeout() -> int:
        raise TimeoutError("peer timed out")

    classified = asyncio.run(run_classified_taskgroup([bad_val_1, bad_timeout, bad_val_2]))
    assert classified["results"] == []
    assert sorted(classified["value_errors"]) == ["invalid port", "missing host"]  # type: ignore[arg-type]
    assert classified["timeouts"] == 1

    async def fatal_runtime() -> int:
        raise RuntimeError("unhandled fatal")

    with pytest.raises(ExceptionGroup) as exc_info:
        asyncio.run(run_classified_taskgroup([bad_val_1, bad_timeout, fatal_runtime]))

    assert len(exc_info.value.exceptions) == 1
    assert isinstance(exc_info.value.exceptions[0], RuntimeError)
    assert str(exc_info.value.exceptions[0]) == "unhandled fatal"
