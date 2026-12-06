from __future__ import annotations

import asyncio
import contextlib
import json
from collections import deque
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Protocol

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

_CENT = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class IngestResult:
    job_id: str
    amount: Decimal
    status: str


class JobFetcherProtocol(Protocol):
    async def fetch_amount(self, job_id: str) -> str: ...


class IngestRequest(BaseModel):
    job_ids: list[str] = Field(min_length=1)


@dataclass(frozen=True)
class _EventItem:
    id: str
    event: str
    data: dict[str, object]


class _EventBroker:
    def __init__(self, max_queue_size: int = 100, history_size: int = 100) -> None:
        self._max_queue_size = max_queue_size
        self._subscribers: set[asyncio.Queue[_EventItem]] = set()
        self._history: deque[_EventItem] = deque(maxlen=history_size)
        self._seq = 0

    def subscribe(self, last_event_id: str | None = None) -> asyncio.Queue[_EventItem]:
        queue: asyncio.Queue[_EventItem] = asyncio.Queue(maxsize=self._max_queue_size)
        target = (last_event_id or "").strip()
        if target:
            history = list(self._history)
            for idx, item in enumerate(history):
                if item.id == target:
                    for missed in history[idx + 1 :]:
                        self._enqueue(queue, missed)
                    break
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[_EventItem]) -> None:
        self._subscribers.discard(queue)

    def publish(self, event: str, data: dict[str, object]) -> _EventItem:
        self._seq += 1
        item = _EventItem(id=f"evt-{self._seq}", event=event, data=data)
        self._history.append(item)
        for queue in list(self._subscribers):
            self._enqueue(queue, item)
        return item

    @staticmethod
    def _enqueue(queue: asyncio.Queue[_EventItem], item: _EventItem) -> None:
        try:
            queue.put_nowait(item)
        except asyncio.QueueFull:
            with contextlib.suppress(asyncio.QueueEmpty):
                queue.get_nowait()
            queue.put_nowait(item)


async def fetch_batch(
    fetcher: JobFetcherProtocol,
    job_ids: list[str],
    *,
    max_concurrency: int = 2,
    timeout_sec: float = 0.05,
) -> list[IngestResult]:
    """Fetch and parse job amounts concurrently with Semaphore + timeout and CancelledError safety."""
    sem = asyncio.Semaphore(max_concurrency)

    async def _one(job_id: str) -> IngestResult:
        async with sem:
            try:
                async with asyncio.timeout(timeout_sec):
                    raw = await fetcher.fetch_amount(job_id)
                amount = Decimal(raw).quantize(_CENT, rounding=ROUND_HALF_UP)
                return IngestResult(job_id=job_id, amount=amount, status="OK")
            except asyncio.CancelledError:
                raise
            except TimeoutError:
                return IngestResult(job_id=job_id, amount=Decimal("0.00"), status="TIMED_OUT")
            except (InvalidOperation, ValueError, Exception):
                return IngestResult(job_id=job_id, amount=Decimal("0.00"), status="FAILED")

    return list(await asyncio.gather(*(_one(jid) for jid in job_ids)))


def create_capstone_app(
    fetcher: JobFetcherProtocol,
    *,
    max_concurrency: int = 2,
    timeout_sec: float = 0.05,
    on_shutdown: Callable[[], None] | None = None,
) -> FastAPI:
    """Create FastAPI app with lifespan shutdown hook, RFC 9457 errors, POST /jobs/ingest, and SSE stream."""
    broker = _EventBroker()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.shutting_down = False
        try:
            yield
        finally:
            app.state.shutting_down = True
            if on_shutdown is not None:
                on_shutdown()

    app = FastAPI(title="Field Survival Capstone", lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            media_type="application/problem+json",
            content={
                "type": "urn:problem:validation-error",
                "title": "Validation Failed",
                "status": 422,
                "detail": f"{len(exc.errors())} validation error(s) in request",
                "instance": request.url.path,
            },
        )

    @app.post("/jobs/ingest")
    async def ingest_jobs(request: Request, body: IngestRequest) -> JSONResponse:
        if getattr(request.app.state, "shutting_down", False):
            return JSONResponse(
                status_code=503,
                media_type="application/problem+json",
                content={
                    "type": "urn:problem:shutting-down",
                    "title": "Service Unavailable",
                    "status": 503,
                    "detail": "Service is shutting down",
                    "instance": request.url.path,
                },
            )

        results = await fetch_batch(
            fetcher,
            body.job_ids,
            max_concurrency=max_concurrency,
            timeout_sec=timeout_sec,
        )
        serialized: list[dict[str, object]] = []
        for res in results:
            payload: dict[str, object] = {
                "job_id": res.job_id,
                "amount": str(res.amount),
                "status": res.status,
            }
            broker.publish("job.ingested", payload)
            serialized.append(payload)
        return JSONResponse(status_code=200, content={"results": serialized})

    @app.get("/jobs/events/stream")
    async def stream_job_events(
        request: Request,
        max_events: int | None = None,
    ) -> StreamingResponse:
        last_id = request.headers.get("Last-Event-ID")

        async def _iter() -> AsyncIterator[str]:
            queue = broker.subscribe(last_event_id=last_id)
            sent = 0
            try:
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        item = await asyncio.wait_for(queue.get(), timeout=0.05)
                    except TimeoutError:
                        yield ": heartbeat\n\n"
                        continue
                    yield (
                        f"id: {item.id}\n"
                        f"event: {item.event}\n"
                        f"data: {json.dumps(item.data)}\n\n"
                    )
                    sent += 1
                    if max_events is not None and sent >= max_events:
                        break
            finally:
                broker.unsubscribe(queue)

        return StreamingResponse(_iter(), media_type="text/event-stream")

    return app
