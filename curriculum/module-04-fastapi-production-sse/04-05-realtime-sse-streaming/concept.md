## Real-Time Server-Sent Events (SSE) Streaming in FastAPI

Server-Sent Events (`text/event-stream`) let FastAPI push real-time notifications over plain HTTP without WebSocket handshake overhead. Production SSE endpoints must get **wire framing**, **keepalive heartbeats**, **bounded queue backpressure**, **`Last-Event-ID` replay**, and **disconnect cleanup** right so slow or abandoned clients never leak memory or miss events on brief reconnects.

### Explicit Contracts

1. **`sse.py` (Framing, Bounded Pub/Sub Broker & Async Generator):**
   * `EventItem` (frozen dataclass): `id: str`, `event: str`, `data: dict[str, object] | str`.
   * `format_sse_event(item: EventItem) -> str`:
     * Serializes `dict` `data` values with `json.dumps(...)` (or uses `str(item.data)` directly). Splits multi-line payloads with `splitlines()` (falling back to `[""]` for an empty string) and emits `id: <id>`, `event: <event>`, and one `data: <line>` per line, terminated by a blank line (`\n\n`).
   * `format_sse_heartbeat(comment: str = "heartbeat") -> str`:
     * Emits an SSE comment frame: `f": {comment}\n\n"`.
   * `EventBroker(max_queue_size: int = 100, history_size: int = 100)`:
     * Raises `ValueError` if `max_queue_size <= 0` or `history_size < 0`.
     * `active_subscribers` property (`int`) returning current subscriber count.
     * `subscribe(last_event_id: str | None = None) -> asyncio.Queue[EventItem]`: registers and returns a **bounded** `asyncio.Queue(maxsize=max_queue_size)`. If a stripped, non-empty `last_event_id` matches an item in the bounded replay buffer (`deque(maxlen=history_size)`), replays all subsequent buffered items (strictly after `last_event_id`) into the new queue using the same bounded drop-oldest policy; if `last_event_id` is `None`, blank, or not found in history, starts from live events only.
     * `unsubscribe(queue: asyncio.Queue[EventItem]) -> None`: safely removes `queue` (idempotent).
     * `publish(event: str, data: dict[str, object] | str, event_id: str | None = None) -> EventItem`: increments `_seq` on every call (even when an explicit `event_id` is passed), uses `event_id` when non-empty or `"evt-1"`, `"evt-2"`, ... otherwise, appends to the bounded replay history, pushes to every subscriber queue using **drop-oldest backpressure** (if full, discard one oldest item with `get_nowait()` before `put_nowait(item)` so `publish()` never blocks or raises `asyncio.QueueFull`), and returns the `EventItem`.
   * `async def stream_events(request: Request, broker: EventBroker, *, heartbeat_interval: float = 0.05, max_events: int | None = None, last_event_id: str | None = None, on_disconnect: Callable[[], None] | None = None) -> AsyncIterator[str]`:
     * Resolves `last_event_id` (falling back to `request.headers.get("Last-Event-ID")` if `request` exposes `headers` and `last_event_id is None`), subscribes to `broker`, and loops inside `try ... finally:`:
       * Break if `await request.is_disconnected()`.
       * Await `queue.get()` with `asyncio.wait_for(..., timeout=heartbeat_interval)`; on `TimeoutError`, yield `format_sse_heartbeat()`.
       * On event arrival, yield `format_sse_event(item)`, increment `sent`, and break once `max_events is not None and sent >= max_events` (so if called directly with `max_events <= 0`, the loop terminates after the first emitted event).
       * In `finally:` (including on `asyncio.CancelledError`), ALWAYS call `broker.unsubscribe(queue)` and invoke `on_disconnect()` if provided.

2. **`app.py` (Endpoints):**
   * `create_app(broker: EventBroker | None = None, *, heartbeat_interval: float = 0.05, on_disconnect: Callable[[], None] | None = None) -> FastAPI`:
     * `POST /events` (`201`): accepts `{"event": str, "data": dict}`, calls `broker.publish(...)`, and returns `{"id": ..., "event": ..., "data": ...}`.
     * `GET /events/stream`: accepts optional `max_events: int | None = Query(ge=1)` (rejecting `max_events <= 0` with `422`) and optional `Last-Event-ID` header (`Header(alias="Last-Event-ID")`), forwarding `last_event_id` into `stream_events(...)` inside `StreamingResponse` with `media_type="text/event-stream"` and headers `{"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}`.

### Production Pitfalls to Avoid
* **Unbounded subscriber queues:** `asyncio.Queue()` without `maxsize` lets one slow or half-open consumer grow memory without bound until OOM.
* **Holding `Depends(get_db)` across an SSE stream:** FastAPI keeps generator dependencies open until the stream closes; injecting a DB session into a long-lived SSE endpoint exhausts the connection pool. Query short-lived state before returning `StreamingResponse`, and never run blocking sync I/O inside the async stream generator.
