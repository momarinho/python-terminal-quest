from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

import pytest
from client import AsyncPoolClient, PoolTimeoutError


@dataclass
class FakeTransport:
    connect_delays: dict[str, float] = field(default_factory=dict)
    read_delays: dict[str, float] = field(default_factory=dict)
    read_errors: set[str] = field(default_factory=set)
    closed_conns: list[str] = field(default_factory=list)

    async def connect(self, url: str) -> str:
        delay = self.connect_delays.get(url, 0.0)
        if delay:
            await asyncio.sleep(delay)
        return url

    async def read(self, conn: str) -> str:
        delay = self.read_delays.get(conn, 0.0)
        if delay:
            await asyncio.sleep(delay)
        if conn in self.read_errors:
            raise ConnectionResetError(f"upstream reset on {conn}")
        return f"payload:{conn}"

    async def close(self, conn: str) -> None:
        self.closed_conns.append(conn)


def test_separate_connect_and_read_timeout_phases() -> None:
    async def _run() -> None:
        transport = FakeTransport(
            connect_delays={"https://slow-tcp.internal": 0.15},
            read_delays={"https://slow-body.internal": 0.15},
        )
        client = AsyncPoolClient(
            transport,
            max_concurrency=2,
            connect_timeout=0.02,
            read_timeout=0.04,
        )

        with pytest.raises(PoolTimeoutError) as connect_exc:
            await client.fetch("https://slow-tcp.internal")
        assert connect_exc.value.phase == "connect"

        with pytest.raises(PoolTimeoutError) as read_exc:
            await client.fetch("https://slow-body.internal")
        assert read_exc.value.phase == "read"
        assert "https://slow-body.internal" in transport.closed_conns
        assert client.available_slots == 2

    asyncio.run(_run())


def test_no_semaphore_leak_on_errors_and_cancellation_propagates() -> None:
    async def _run() -> None:
        transport = FakeTransport(
            read_delays={"https://hang.internal": 0.5},
            read_errors={"https://bad-1.internal", "https://bad-2.internal"},
        )
        client = AsyncPoolClient(
            transport,
            max_concurrency=2,
            connect_timeout=0.03,
            read_timeout=0.05,
        )

        results = await client.fetch_many(
            [
                "https://bad-1.internal",
                "https://bad-2.internal",
                "https://good-1.internal",
            ]
        )
        assert results[0]["ok"] is False
        assert results[1]["ok"] is False
        assert results[2] == {
            "url": "https://good-1.internal",
            "ok": True,
            "body": "payload:https://good-1.internal",
        }
        assert client.available_slots == 2

        task = asyncio.create_task(client.fetch("https://hang.internal"))
        await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert client.available_slots == 2

    asyncio.run(_run())
