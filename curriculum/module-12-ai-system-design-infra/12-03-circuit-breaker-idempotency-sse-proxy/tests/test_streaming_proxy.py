from __future__ import annotations

import asyncio
import threading
from collections.abc import Iterator

import pytest
from streaming_proxy import (
    CircuitBreaker,
    CircuitOpenError,
    IdempotencyConflictError,
    IdempotencyStore,
    format_sse_frame,
    stream_sse_proxy,
)


class FakeClock:
    def __init__(self, now: float = 0.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


class FakeRequest:
    def __init__(self, disconnect_after: int | None = None) -> None:
        self._disconnect_after = disconnect_after
        self._checks = 0

    async def is_disconnected(self) -> bool:
        self._checks += 1
        if self._disconnect_after is None:
            return False
        return self._checks > self._disconnect_after


class ClosableTokenStream(Iterator[str]):
    def __init__(self, tokens: list[str]) -> None:
        self._tokens = tokens
        self._idx = 0
        self.closed = False

    def __iter__(self) -> ClosableTokenStream:
        return self

    def __next__(self) -> str:
        if self._idx >= len(self._tokens):
            raise StopIteration
        tok = self._tokens[self._idx]
        self._idx += 1
        return tok

    def close(self) -> None:
        self.closed = True


def test_circuit_breaker_transitions_and_non_blocking_io() -> None:
    clock = FakeClock(10.0)
    breaker = CircuitBreaker(failure_threshold=2, recovery_timeout=5.0, clock=clock)

    def fail() -> str:
        raise RuntimeError("upstream 503")

    with pytest.raises(RuntimeError):
        breaker.call(fail)
    assert breaker.state == "CLOSED"

    with pytest.raises(RuntimeError):
        breaker.call(fail)
    assert breaker.state == "OPEN"

    with pytest.raises(CircuitOpenError):
        breaker.call(lambda: "blocked")

    clock.now += 5.0
    assert breaker.state == "HALF_OPEN"

    entered = threading.Event()
    release = threading.Event()

    def slow_probe() -> str:
        entered.set()
        release.wait(timeout=2.0)
        return "ok"

    results: list[str] = []
    t = threading.Thread(target=lambda: results.append(breaker.call(slow_probe)))
    t.start()
    assert entered.wait(timeout=1.0)

    # Lock must NOT be held across slow_probe, so concurrent call fails fast immediately
    with pytest.raises(CircuitOpenError):
        breaker.call(lambda: "second-probe")

    release.set()
    t.join(timeout=2.0)
    assert results == ["ok"]
    assert breaker.state == "CLOSED"


def test_idempotency_store_replay_conflict_and_ttl() -> None:
    clock = FakeClock(100.0)
    store = IdempotencyStore(ttl_seconds=10.0, clock=clock)
    calls = 0

    def compute() -> str:
        nonlocal calls
        calls += 1
        return f"resp-{calls}"

    val1, hit1 = store.execute("req-1", "hash-a", compute)
    assert (val1, hit1) == ("resp-1", False)

    val2, hit2 = store.execute("req-1", "hash-a", compute)
    assert (val2, hit2) == ("resp-1", True)
    assert calls == 1

    with pytest.raises(IdempotencyConflictError):
        store.execute("req-1", "hash-b", compute)

    clock.now += 10.0
    val3, hit3 = store.execute("req-1", "hash-b", compute)
    assert (val3, hit3) == ("resp-2", False)
    assert calls == 2


def test_sse_proxy_streams_and_cancels_on_disconnect() -> None:
    async def _run() -> None:
        stream_ok = ClosableTokenStream(["Hello", " world"])
        disconnected_calls = 0

        def on_disc() -> None:
            nonlocal disconnected_calls
            disconnected_calls += 1

        frames_ok = [
            frame
            async for frame in stream_sse_proxy(
                FakeRequest(), stream_ok, on_disconnect=on_disc
            )
        ]
        assert len(frames_ok) == 3
        assert "event: token" in frames_ok[0]
        assert "data: [DONE]" in frames_ok[2]
        assert stream_ok.closed is True
        assert disconnected_calls == 1

        stream_cut = ClosableTokenStream(["one", "two", "three"])
        frames_cut = [
            frame
            async for frame in stream_sse_proxy(
                FakeRequest(disconnect_after=1), stream_cut, on_disconnect=on_disc
            )
        ]
        assert len(frames_cut) == 1
        assert stream_cut.closed is True
        assert disconnected_calls == 2
        assert format_sse_frame("ping", "ok").endswith("\n\n")

    asyncio.run(_run())
