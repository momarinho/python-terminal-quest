## Production FastAPI: Layered Service, RFC 9457, `contextvars` & SSE

Production FastAPI services separate HTTP routing from domain logic via `Protocol` ports, return standardized **RFC 9457** `application/problem+json` errors, propagate correlation IDs safely across `async` tasks using `contextvars.ContextVar`, and stream real-time updates over **Server-Sent Events (SSE)** with bounded queues and `Last-Event-ID` replay.

### Contracts
1. **`errors.py` — RFC 9457 Domain Errors:**
   * `DomainProblemError(Exception)` with `status_code = 400`, `error_type = "urn:problem:bad-request"`, `title = "Bad Request"`, and `self.detail = detail`.
   * `NotFoundError(DomainProblemError)` (`status_code = 404`, `error_type = "urn:problem:not-found"`, `title = "Resource Not Found"`).
   * `ConflictError(DomainProblemError)` (`status_code = 409`, `error_type = "urn:problem:conflict"`, `title = "Conflict"`).

2. **`sse.py` — Bounded `EventBroker` & SSE Formatting:**
   * `EventItem(id: str, event: str, data: dict[str, object] | str)` (`@dataclass(frozen=True)`).
   * `format_sse_event(item)` -> `id: ...\nevent: ...\ndata: ...\n\n` (JSON-encoding `dict` data).
   * `EventBroker(max_queue_size=100, history_size=100)`:
     * `subscribe(last_event_id: str | None = None) -> asyncio.Queue[EventItem]`: replays missed history items **after** `last_event_id` into a bounded queue.
     * `unsubscribe(queue)` discards the queue; `publish(event, data, event_id=None) -> EventItem` assigns `evt-{seq}` when `event_id is None`, appends to history, and enqueues to all active subscribers (dropping oldest on `QueueFull`).
   * `stream_events(request, broker, *, heartbeat_interval=0.05, max_events=None, last_event_id=None)`: yields formatted SSE events (or `: heartbeat\n\n` on timeout), and always unsubscribes in `finally`.

3. **`app.py` — Layered FastAPI App & Middleware:**
   * `REQUEST_ID_CTX: ContextVar[str | None] = ContextVar("request_id", default=None)`
   * `TicketCreate` (`id`, `title` non-blank; `priority: int = Field(default=3, ge=1, le=5)`) and `TicketOut`.
   * `TicketService(repo, broker)`:
     * `create_ticket(payload) -> TicketOut`: raises `ConflictError` if ID exists; saves ticket and publishes `"ticket.created"` with `{"id": ticket.id, "title": ticket.title, "request_id": REQUEST_ID_CTX.get()}`.
     * `get_ticket(ticket_id) -> TicketOut`: raises `NotFoundError` if missing.
   * `create_app() -> FastAPI`:
     * HTTP middleware reads `X-Request-ID` (or generates `uuid4()`), sets `REQUEST_ID_CTX`, echoes `X-Request-ID` on the response, and resets the `ContextVar` token in `finally`.
     * Exception handlers for `DomainProblemError` and `RequestValidationError` (422) returning `media_type="application/problem+json"` with `type`, `title`, `status`, `detail`, `instance`.
     * Routes: `POST /tickets` (201), `GET /tickets/{ticket_id}` (200), `GET /tickets/events/stream` (`StreamingResponse(..., media_type="text/event-stream")` accepting `max_events: int | None = None` query param and `Last-Event-ID` header).
