from __future__ import annotations

import threading

import pytest
from breaker import CircuitBreaker, CircuitOpenError


def test_invalid_config_raises_value_error() -> None:
    with pytest.raises(ValueError):
        CircuitBreaker(failure_threshold=0)
    with pytest.raises(ValueError):
        CircuitBreaker(recovery_timeout=-1.0)
    with pytest.raises(ValueError):
        CircuitBreaker(half_open_max_calls=0)


def test_trips_open_after_threshold_and_fast_fails() -> None:
    now = 100.0
    cb = CircuitBreaker(failure_threshold=2, recovery_timeout=10.0, clock=lambda: now)

    def fail() -> None:
        raise OSError("upstream 503")

    with pytest.raises(OSError):
        cb.call(fail)
    assert cb.state == "CLOSED"
    assert cb.call(lambda: "ok") == "ok"
    assert cb.state == "CLOSED"

    with pytest.raises(OSError):
        cb.call(fail)
    with pytest.raises(OSError):
        cb.call(fail)
    assert cb.state == "OPEN"

    called = False

    def should_not_run() -> str:
        nonlocal called
        called = True
        return "nope"

    with pytest.raises(CircuitOpenError):
        cb.call(should_not_run)
    assert called is False


def test_half_open_probe_recovers_to_closed_or_retrips_open() -> None:
    now = 50.0
    cb = CircuitBreaker(failure_threshold=1, recovery_timeout=15.0, clock=lambda: now)

    def fail() -> None:
        raise RuntimeError("timeout")

    with pytest.raises(RuntimeError):
        cb.call(fail)
    assert cb.state == "OPEN"

    now += 15.0
    assert cb.state == "HALF_OPEN"

    with pytest.raises(RuntimeError):
        cb.call(fail)
    assert cb.state == "OPEN"

    now += 15.0
    assert cb.state == "HALF_OPEN"
    assert cb.call(lambda: "recovered") == "recovered"
    assert cb.state == "CLOSED"


def test_lock_released_before_io_and_half_open_probe_cap_enforced() -> None:
    now = 0.0
    cb = CircuitBreaker(
        failure_threshold=1,
        recovery_timeout=5.0,
        half_open_max_calls=1,
        clock=lambda: now,
    )

    with pytest.raises(OSError):
        cb.call(lambda: (_ for _ in ()).throw(OSError("down")))
    assert cb.state == "OPEN"

    now = 5.0
    entered_io = threading.Event()
    release_io = threading.Event()
    results: list[str] = []

    def slow_probe() -> str:
        entered_io.set()
        assert release_io.wait(timeout=2.0)
        return "probe-ok"

    t = threading.Thread(target=lambda: results.append(cb.call(slow_probe)))
    t.start()
    assert entered_io.wait(timeout=1.0)

    # Lock must NOT be held during slow_probe I/O:
    # 1. Reading cb.state returns immediately
    assert cb.state == "HALF_OPEN"
    # 2. A concurrent second caller fast-fails immediately with CircuitOpenError
    with pytest.raises(CircuitOpenError):
        cb.call(lambda: "second-caller")

    release_io.set()
    t.join(timeout=2.0)
    assert results == ["probe-ok"]
    assert cb.state == "CLOSED"
