import asyncio

import httpx
import pytest
from async_fetcher import AsyncBatchFetcher, FetchClientError


def test_async_batch_fetcher_enforces_semaphore_and_retries() -> None:
    in_flight = 0
    peak_in_flight = 0
    attempts_by_path: dict[str, int] = {}
    sleeps: list[float] = []

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal in_flight, peak_in_flight
        in_flight += 1
        peak_in_flight = max(peak_in_flight, in_flight)
        try:
            await asyncio.sleep(0.02)
            path = request.url.path
            attempts_by_path[path] = attempts_by_path.get(path, 0) + 1
            if path == "/flaky" and attempts_by_path[path] == 1:
                return httpx.Response(503)
            return httpx.Response(200, json={"path": path})
        finally:
            in_flight -= 1

    async def run() -> None:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(base_url="https://mock.local", transport=transport) as client:
            fetcher = AsyncBatchFetcher(
                client,
                max_concurrency=2,
                max_retries=2,
                base_delay=0.1,
                sleep_fn=fake_sleep,
            )
            results = await fetcher.fetch_all(["/a", "/flaky", "/b", "/c", "/d"])
            assert [r["path"] for r in results] == ["/a", "/flaky", "/b", "/c", "/d"]

    asyncio.run(run())
    assert peak_in_flight <= 2
    assert sleeps == [0.1]


def test_async_batch_fetcher_raises_on_404_and_timeout_exhaustion() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/timeout":
            raise httpx.ReadTimeout("timed out", request=request)
        return httpx.Response(404)

    async def noop_sleep(_delay: float) -> None:
        return None

    async def run() -> None:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(base_url="https://mock.local", transport=transport) as client:
            fetcher = AsyncBatchFetcher(client, max_retries=1, sleep_fn=noop_sleep)
            with pytest.raises(FetchClientError):
                await fetcher.fetch_one("/missing")
            with pytest.raises(FetchClientError):
                await fetcher.fetch_one("/timeout")

    asyncio.run(run())


def test_async_batch_fetcher_releases_semaphore_during_backoff() -> None:
    sleep_entered = asyncio.Event()
    other_done = asyncio.Event()
    flaky_calls = 0

    async def fake_sleep(_delay: float) -> None:
        sleep_entered.set()
        await asyncio.wait_for(other_done.wait(), timeout=0.2)

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal flaky_calls
        if request.url.path == "/flaky":
            flaky_calls += 1
            if flaky_calls == 1:
                return httpx.Response(503)
            return httpx.Response(200, json={"path": "/flaky"})
        other_done.set()
        return httpx.Response(200, json={"path": request.url.path})

    async def run() -> tuple[dict[str, object], dict[str, object]]:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(base_url="https://mock.local", transport=transport) as client:
            fetcher = AsyncBatchFetcher(
                client,
                max_concurrency=1,
                max_retries=1,
                base_delay=0.1,
                sleep_fn=fake_sleep,
            )
            async with asyncio.TaskGroup() as tg:
                t_flaky = tg.create_task(fetcher.fetch_one("/flaky"))
                await asyncio.wait_for(sleep_entered.wait(), timeout=0.2)
                t_other = tg.create_task(fetcher.fetch_one("/other"))
            return t_flaky.result(), t_other.result()

    res_flaky, res_other = asyncio.run(run())
    assert res_flaky == {"path": "/flaky"}
    assert res_other == {"path": "/other"}
