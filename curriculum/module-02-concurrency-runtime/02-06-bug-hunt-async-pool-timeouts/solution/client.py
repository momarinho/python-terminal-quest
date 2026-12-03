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
    """Bounded concurrent fetcher with separate connect/read timeouts and leak-free slots."""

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
        async with self._semaphore:
            try:
                conn = await asyncio.wait_for(
                    self._transport.connect(url),
                    timeout=self.connect_timeout,
                )
            except TimeoutError as exc:
                raise PoolTimeoutError("connect", url) from exc

            try:
                body = await asyncio.wait_for(
                    self._transport.read(conn),
                    timeout=self.read_timeout,
                )
                return {"url": url, "ok": True, "body": body}
            except TimeoutError as exc:
                raise PoolTimeoutError("read", url) from exc
            finally:
                await self._transport.close(conn)

    async def fetch_many(self, urls: list[str]) -> list[dict[str, object]]:
        async def _safe_one(url: str) -> dict[str, object]:
            try:
                return await self.fetch(url)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                return {"url": url, "ok": False, "error": f"{type(exc).__name__}: {exc}"}

        return list(await asyncio.gather(*(_safe_one(u) for u in urls)))
