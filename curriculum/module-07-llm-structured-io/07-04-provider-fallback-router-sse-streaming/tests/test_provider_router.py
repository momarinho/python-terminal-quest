from collections.abc import Iterator

import pytest
from provider_router import (
    AllProvidersFailedError,
    ProviderError,
    ProviderRoute,
    ProviderRouter,
)


class FakeClock:
    def __init__(self, start: float = 100.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now


class FakeProvider:
    def __init__(
        self,
        name: str,
        *,
        completion: str = "ok",
        tokens: list[str] | None = None,
        fail_complete: ProviderError | None = None,
        fail_stream_before: ProviderError | None = None,
        fail_stream_after_one: ProviderError | None = None,
    ) -> None:
        self.name = name
        self.completion = completion
        self.tokens = list(tokens or ["hello", " ", "world"])
        self.fail_complete = fail_complete
        self.fail_stream_before = fail_stream_before
        self.fail_stream_after_one = fail_stream_after_one
        self.complete_calls = 0
        self.stream_closed = False

    def complete(self, prompt: str) -> str:
        self.complete_calls += 1
        if self.fail_complete is not None:
            raise self.fail_complete
        return f"{self.completion}:{prompt}"

    def stream_tokens(self, prompt: str) -> Iterator[str]:
        if self.fail_stream_before is not None:
            raise self.fail_stream_before
        try:
            for idx, tok in enumerate(self.tokens):
                if idx == 1 and self.fail_stream_after_one is not None:
                    raise self.fail_stream_after_one
                yield tok
        finally:
            self.stream_closed = True


def test_cascading_fallback_circuit_breaker_and_recovery() -> None:
    clock = FakeClock()
    primary = FakeProvider(
        "primary",
        fail_complete=ProviderError("primary", "503 upstream down", retryable=True, status_code=503),
    )
    secondary = FakeProvider("secondary", completion="backup")
    router = ProviderRouter(
        [ProviderRoute("primary", primary), ProviderRoute("secondary", secondary)],
        failure_threshold=2,
        recovery_timeout_sec=30.0,
        clock=clock,
    )

    res1 = router.complete("ping")
    assert res1.provider == "secondary"
    assert res1.fallback_used is True
    assert router.breaker_state("primary") == "CLOSED"

    res2 = router.complete("ping2")
    assert res2.provider == "secondary"
    assert router.breaker_state("primary") == "OPEN"
    assert primary.complete_calls == 2

    res3 = router.complete("ping3")
    assert res3.skipped_open_providers == ["primary"]
    assert primary.complete_calls == 2

    clock.now += 30.0
    assert router.breaker_state("primary") == "HALF_OPEN"
    primary.fail_complete = None
    res4 = router.complete("ping4")
    assert res4.provider == "primary"
    assert res4.fallback_used is False
    assert router.breaker_state("primary") == "CLOSED"


def test_non_retryable_error_fails_immediately() -> None:
    primary = FakeProvider(
        "primary",
        fail_complete=ProviderError("primary", "400 bad schema", retryable=False, status_code=400),
    )
    secondary = FakeProvider("secondary", completion="should-not-run")
    router = ProviderRouter(
        [ProviderRoute("primary", primary), ProviderRoute("secondary", secondary)],
        failure_threshold=1,
    )

    with pytest.raises(ProviderError):
        router.complete("bad")
    assert secondary.complete_calls == 0
    assert router.breaker_state("primary") == "CLOSED"

    failing_secondary = FakeProvider(
        "secondary",
        fail_complete=ProviderError("secondary", "429 rate limit", retryable=True, status_code=429),
    )
    primary.fail_complete = ProviderError("primary", "503", retryable=True)
    router2 = ProviderRouter([ProviderRoute("primary", primary), ProviderRoute("secondary", failing_secondary)])
    with pytest.raises(AllProvidersFailedError):
        router2.complete("x")


def test_sse_streaming_fallback_midstream_error_and_cancellation() -> None:
    broken_primary = FakeProvider(
        "primary",
        fail_stream_before=ProviderError("primary", "connect timeout", retryable=True),
    )
    healthy_secondary = FakeProvider("secondary", tokens=["alpha", "beta"])
    router = ProviderRouter(
        [ProviderRoute("primary", broken_primary), ProviderRoute("secondary", healthy_secondary)]
    )

    frames = list(router.stream_sse("hi"))
    assert len(frames) == 3
    assert "event: token" in frames[0] and '"alpha"' in frames[0]
    assert "event: token" in frames[1] and '"beta"' in frames[1]
    assert "event: done" in frames[2] and '"tokens": 2' in frames[2]
    assert healthy_secondary.stream_closed is True

    cancelled_providers: list[str] = []
    long_provider = FakeProvider("primary", tokens=["t1", "t2", "t3"])
    router_cancel = ProviderRouter([ProviderRoute("primary", long_provider)])
    stream = router_cancel.stream_sse("hi", on_cancel=cancelled_providers.append)
    first = next(stream)
    assert '"t1"' in first
    stream.close()
    assert long_provider.stream_closed is True
    assert cancelled_providers == ["primary"]

    flaky_mid = FakeProvider(
        "primary",
        tokens=["t1", "t2"],
        fail_stream_after_one=ProviderError("primary", "stream reset", retryable=True),
    )
    router_mid = ProviderRouter([ProviderRoute("primary", flaky_mid), ProviderRoute("secondary", healthy_secondary)])
    mid_frames = list(router_mid.stream_sse("hi"))
    assert '"t1"' in mid_frames[0]
    assert "event: error" in mid_frames[1]
    assert all("secondary" not in f for f in mid_frames)
