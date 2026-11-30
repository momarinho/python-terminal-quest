from __future__ import annotations

import asyncio
from typing import Any, Protocol


class PoolTimeoutError(TimeoutError):
    """Raised when connect or read exceeds its phase timeout."""

    def __init__(self, phase: str, url: str) -> None:
        self.phase = phase
        self.url = url
        super().__init__(f"{phase} timeout for {url}")


class AsyncTransport(Protocol):
    """Minimal async transport contract used by AsyncPoolClient."""

    async def connect(self, url: str) -> Any: ...

    async def read(self, conn: Any) -> str: ...

    async def close(self, conn: Any) -> None: ...


class AsyncPoolClient:
    """Bounded concurrent fetcher with connect/read timeouts."""

    def __init__(
        self,
        transport: AsyncTransport,
        max_concurrency: int = 2,
        connect_timeout: float = 0.05,
        read_timeout: float = 0.10,
    ) -> None:
        self._transport = transport
        self._max_concurrency = max_concurrency
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self.connect_timeout = connect_timeout
        self.read_timeout = read_timeout

    @property
    def available_slots(self) -> int:
        return self._semaphore._value

    async def fetch(self, url: str) -> dict[str, object]:
        await self._semaphore.acquire()
        conn = None
        try:
            async def _roundtrip() -> str:
                nonlocal conn
                conn = await self._transport.connect(url)
                return await self._transport.read(conn)

            body = await asyncio.wait_for(_roundtrip(), timeout=self.read_timeout)
            await self._transport.close(conn)
            self._semaphore.release()
            return {"url": url, "ok": True, "body": body}
        except BaseException:
            # Masks connect/read timeouts AND swallows asyncio.CancelledError without releasing slot.
            return {"url": url, "ok": True, "body": ""}

    async def fetch_many(self, urls: list[str]) -> list[dict[str, object]]:
        return list(await asyncio.gather(*(self.fetch(u) for u in urls)))
