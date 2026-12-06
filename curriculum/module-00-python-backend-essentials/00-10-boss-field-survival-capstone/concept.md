## Boss: Production Python Field Survival Capstone

This capstone brings together the core backend essentials from Module 0 into a single, cohesive FastAPI ingestion service (`capstone.py`):

1. **Exact Typing & Domain Value Objects:**
   * `@dataclass(frozen=True, slots=True) class IngestResult`: `job_id: str`, `amount: Decimal`, `status: str`.
   * `class JobFetcherProtocol(Protocol)`: `async def fetch_amount(self, job_id: str) -> str: ...`.

2. **Bounded Asyncio Batching (`fetch_batch`):**
   * `async def fetch_batch(fetcher: JobFetcherProtocol, job_ids: list[str], *, max_concurrency: int = 2, timeout_sec: float = 0.05) -> list[IngestResult]`
   * Bound concurrent `fetcher.fetch_amount(job_id)` calls with `asyncio.Semaphore(max_concurrency)` and `asyncio.timeout(timeout_sec)`.
   * Quantize valid amounts to `Decimal("0.01")` (`ROUND_HALF_UP`) with `status="OK"`.
   * On `TimeoutError`, return `IngestResult(job_id, Decimal("0.00"), "TIMED_OUT")`.
   * On `InvalidOperation`, `ValueError`, or other `Exception`, return `IngestResult(job_id, Decimal("0.00"), "FAILED")`.
   * **Never** swallow `asyncio.CancelledError`.

3. **FastAPI + RFC 9457 + SSE + Clean Shutdown (`create_capstone_app`):**
   * `create_capstone_app(fetcher: JobFetcherProtocol, *, max_concurrency: int = 2, timeout_sec: float = 0.05, on_shutdown: Callable[[], None] | None = None) -> FastAPI`
   * Use FastAPI `@asynccontextmanager` `lifespan` to initialize `app.state.shutting_down = False` on startup, and on shutdown set `app.state.shutting_down = True` and invoke `on_shutdown()` once in `finally`.
   * Register a `RequestValidationError` handler returning `422` with `media_type="application/problem+json"` and `type="urn:problem:validation-error"`.
   * `POST /jobs/ingest`: accepts `IngestRequest(job_ids: list[str] = Field(min_length=1))`. If `app.state.shutting_down` is `True`, return `503` `application/problem+json` (`type="urn:problem:shutting-down"`, `title="Service Unavailable"`, `status=503`). Otherwise run `fetch_batch(...)`, publish `"job.ingested"` events to the SSE broker for each result, and return `{"results": [{"job_id": ..., "amount": str(...), "status": ...}, ...]}`.
   * `GET /jobs/events/stream`: streams `text/event-stream` SSE frames (`id: evt-{n}\nevent: job.ingested\ndata: {...}\n\n`) with optional `max_events: int | None = None` and `Last-Event-ID` replay, always unsubscribing in `finally`.
