import hashlib
import tracemalloc
from concurrent.futures import ThreadPoolExecutor

from runtime_pools import (
    ThreadSafeCounter,
    hash_payloads_parallel,
    profile_memory_peak,
    run_io_batch,
    run_io_batch_resilient,
)


def test_thread_safe_counter_and_resilient_io_batch() -> None:
    counter = ThreadSafeCounter()
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda _: counter.increment(1), range(400)))
    assert counter.value == 400
    assert counter.reset() == 400
    assert counter.value == 0

    ordered = run_io_batch([lambda i=idx: i * 10 for idx in range(5)], max_workers=3)
    assert ordered == [0, 10, 20, 30, 40]

    def _flaky(i: int) -> str:
        if i == 1:
            raise RuntimeError("boom")
        return f"ok-{i}"

    res, errs = run_io_batch_resilient([lambda i=i: _flaky(i) for i in range(3)], fallback="err")
    assert res == ["ok-0", "err", "ok-2"]
    assert errs == 1


def test_process_pool_and_tracemalloc_discipline() -> None:
    payloads = ["alpha", "beta", "gamma"]
    expected = [hashlib.sha256(p.encode()).hexdigest() for p in payloads]
    assert hash_payloads_parallel(payloads, max_workers=2) == expected

    tracemalloc.start()
    try:
        report = profile_memory_peak(lambda: [bytearray(4096) for _ in range(20)])
        assert isinstance(report["peak_bytes"], int)
        assert report["peak_bytes"] > 0
        # Must NOT stop pre-existing tracemalloc session
        assert tracemalloc.is_tracing() is True
    finally:
        tracemalloc.stop()
