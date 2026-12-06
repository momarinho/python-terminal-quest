from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from fastapi import FastAPI


@dataclass(frozen=True, slots=True)
class IngestResult:
    job_id: str
    amount: Decimal
    status: str


class JobFetcherProtocol(Protocol):
    async def fetch_amount(self, job_id: str) -> str: ...


async def fetch_batch(
    fetcher: JobFetcherProtocol,
    job_ids: list[str],
    *,
    max_concurrency: int = 2,
    timeout_sec: float = 0.05,
) -> list[IngestResult]:
    """Fetch and parse job amounts concurrently with Semaphore + timeout and CancelledError safety."""
    _ = (fetcher, job_ids, max_concurrency, timeout_sec)
    raise NotImplementedError("Implement fetch_batch")


def create_capstone_app(
    fetcher: JobFetcherProtocol,
    *,
    max_concurrency: int = 2,
    timeout_sec: float = 0.05,
    on_shutdown: Callable[[], None] | None = None,
) -> FastAPI:
    """Create FastAPI app with lifespan shutdown hook, RFC 9457 errors, POST /jobs/ingest, and SSE stream."""
    _ = (fetcher, max_concurrency, timeout_sec, on_shutdown)
    raise NotImplementedError("Implement create_capstone_app")
