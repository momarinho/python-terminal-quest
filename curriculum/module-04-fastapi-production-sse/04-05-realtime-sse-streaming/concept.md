## Real-Time Server-Sent Events (SSE) Streaming in FastAPI

Server-Sent Events (`text/event-stream`) let FastAPI push real-time notifications over plain HTTP without WebSocket handshake overhead. Production SSE endpoints must get **wire framing**, **keepalive heartbeats**, and **disconnect cleanup** right so abandoned clients do not leak subscriber queues.

### Explicit Contracts

1. **`sse.py` (Framing, Pub/Sub Broker & Async Generator):**
   * `EventItem` (frozen dataclass): `id: str`, `event: str`, `data: dict[str, object] | str`.
   * `format_sse_event(item: EventItem) -> str`:
     * Emits `id: <id>\n`, `event: <event>\n`, and `data: <json-or-str>\n` (serializing `dict` values with `json.dumps(...)`), terminated by a blank line (`\n\n`).
   * `format_sse_heartbeat(comment: str = "heartbeat") -> str`:
     * Emits an SSE comment frame: `f": {comment}\n\n"`.
   * `EventBroker`:
     * `active_subscribers` property (`int`) returning current subscriber count.
     * `subscribe() -> asyncio.Queue[EventItem]`: registers and returns a per-client queue.
     * `unsubscribe(queue: asyncio.Queue[EventItem]) -> None`: safely removes `queue` (idempotent).
     * `publish(event: str, data: dict[str, object] | str, event_id: str | None = None) -> EventItem`: assigns `event_id` or monotonic `"evt-1"`, `"evt-2"`, ..., pushes to every subscriber queue, and returns the `EventItem`.
   * `async def stream_events(request: Request, broker: EventBroker, *, heartbeat_interval: float = 0.05, max_events: int | None = None, on_disconnect: Callable[[], None] | None = None) -> AsyncIterator[str]`:
     * Subscribes to `broker` and loops inside `try ... finally:`:
       * Break if `await request.is_disconnected()`.
       * Await `queue.get()` with `asyncio.wait_for(..., timeout=heartbeat_interval)`; on `TimeoutError`, yield `format_sse_heartbeat()`.
       * On event arrival, yield `format_sse_event(item)` and stop once `max_events` (if set) is reached.
       * In `finally:` (including on `asyncio.CancelledError`), ALWAYS call `broker.unsubscribe(queue)` and invoke `on_disconnect()` if provided.

2. **`app.py` (Endpoints):**
   * `create_app(broker: EventBroker | None = None, *, heartbeat_interval: float = 0.05, on_disconnect: Callable[[], None] | None = None) -> FastAPI`:
     * `POST /events` (`201`): accepts `{"event": str, "data": dict}`, calls `broker.publish(...)`, and returns `{"id": ..., "event": ..., "data": ...}`.
     * `GET /events/stream`: accepts optional query param `max_events: int | None = None`, returns `StreamingResponse` with `media_type="text/event-stream"` and `Cache-Control: no-cache`.
