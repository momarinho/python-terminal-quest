from __future__ import annotations

import asyncio
from dataclasses import FrozenInstanceError
from decimal import Decimal

import httpx
import pytest
from capstone import IngestResult, create_capstone_app, fetch_batch
from fastapi.testclient import TestClient


class FakeFetcher:
    def __init__(self) -> None:
        self.active = 0
        self.max_seen = 0

    async def fetch_amount(self, job_id: str) -> str:
        self.active += 1
        self.max_seen = max(self.max_seen, self.active)
        try:
            if job_id == "slow":
                await asyncio.sleep(0.20)
                return "99.00"
            if job_id == "hang":
                await asyncio.sleep(0.50)
                return "1.00"
            await asyncio.sleep(0.01)
            if job_id == "bad":
                return "not-a-decimal"
            return "12.345"
        finally:
            self.active -= 1


def test_fetch_batch_concurrency_timeouts_decimal_and_cancellation() -> None:
    async def _run() -> None:
        fetcher = FakeFetcher()
        results = await fetch_batch(
            fetcher,
            ["ok-1", "ok-2", "slow", "bad"],
            max_concurrency=2,
            timeout_sec=0.05,
        )
        assert fetcher.max_seen <= 2
        assert results[0] == IngestResult("ok-1", Decimal("12.35"), "OK")
        assert results[2] == IngestResult("slow", Decimal("0.00"), "TIMED_OUT")
        assert results[3] == IngestResult("bad", Decimal("0.00"), "FAILED")

        with pytest.raises(FrozenInstanceError):
            results[0].status = "MUTATED"  # type: ignore[misc]

        task = asyncio.create_task(fetch_batch(fetcher, ["hang"], timeout_sec=0.50))
        await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(_run())


def test_capstone_fastapi_rfc9457_sse_and_clean_shutdown() -> None:
    shutdown_calls = 0

    def on_shutdown() -> None:
        nonlocal shutdown_calls
        shutdown_calls += 1

    app = create_capstone_app(FakeFetcher(), max_concurrency=2, timeout_sec=0.05, on_shutdown=on_shutdown)

    with TestClient(app) as client:
        bad = client.post("/jobs/ingest", json={"job_ids": []})
        assert bad.status_code == 422
        assert bad.headers["content-type"].startswith("application/problem+json")
        assert bad.json()["type"] == "urn:problem:validation-error"

        ok = client.post("/jobs/ingest", json={"job_ids": ["j1", "slow"]})
        assert ok.status_code == 200
        assert ok.json() == {
            "results": [
                {"job_id": "j1", "amount": "12.35", "status": "OK"},
                {"job_id": "slow", "amount": "0.00", "status": "TIMED_OUT"},
            ]
        }

        async def _stream() -> str:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as aclient:
                chunks: list[str] = []
                async with aclient.stream(
                    "GET",
                    "/jobs/events/stream?max_events=1",
                    headers={"Last-Event-ID": "evt-1"},
                ) as resp:
                    assert resp.status_code == 200
                    assert resp.headers["content-type"].startswith("text/event-stream")
                    async for text in resp.aiter_text():
                        chunks.append(text)
                return "".join(chunks)

        body = asyncio.run(_stream())
        assert "id: evt-2" in body
        assert "event: job.ingested" in body
        assert '"job_id": "slow"' in body

    assert shutdown_calls == 1
    assert app.state.shutting_down is True

    # Post-shutdown requests are rejected with 503 RFC 9457 problem+json
    with TestClient(app) as _:
        pass
    app.state.shutting_down = True
    client_after = TestClient(app)
    rejected = client_after.post("/jobs/ingest", json={"job_ids": ["j3"]})
    assert rejected.status_code == 503
    assert rejected.headers["content-type"].startswith("application/problem+json")
    assert rejected.json()["type"] == "urn:problem:shutting-down"
