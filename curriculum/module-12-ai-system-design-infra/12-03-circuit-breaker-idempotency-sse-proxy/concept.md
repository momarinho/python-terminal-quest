# Circuit Breaker, Idempotency Keys & Cancellation-Safe SSE Proxy

Resilient AI gateways protect both upstream model servers and downstream callers under partial failures, network retries, and mid-stream client disconnects.

---

## 1. Thread-Safe `CircuitBreaker` (Lock-Free I/O)

* States: `"CLOSED"`, `"OPEN"`, `"HALF_OPEN"`.
* **Never hold `self._lock` across `fn()`:** Holding a mutex across an upstream LLM call serializes every thread behind one slow request. Acquire `self._lock` only to read/update state and track `half_open_in_flight` + a `_generation` counter.
* **Transitions:**
  * `CLOSED -> OPEN`: when consecutive failures reach `failure_threshold`.
  * `OPEN -> HALF_OPEN`: when `clock() - opened_at >= recovery_timeout`.
  * `HALF_OPEN`: allows at most `half_open_max_calls` concurrent probes (raising `CircuitOpenError` if slots are exhausted). A successful probe transitions back to `CLOSED` (resetting failures); a failed probe trips back to `OPEN`.

---

## 2. `IdempotencyStore` (Safe Retries)

When a client retries a timed-out gateway request with the same `Idempotency-Key`, the gateway must not double-bill or re-run non-idempotent side effects:
* `execute(key, payload_hash, fn) -> tuple[T, bool]`:
  * Evict entries where `clock() - stored_at >= ttl_seconds`.
  * If `key` is already cached with the **same** `payload_hash`, return `(cached_value, True)`.
  * If `key` is already cached with a **different** `payload_hash`, raise `IdempotencyConflictError`.
  * Otherwise call `fn()` outside the lock, cache `(payload_hash, value, clock())`, and return `(value, False)`.

---

## 3. Cancellation-Safe SSE Streaming Proxy

* `format_sse_frame(event, data, event_id=None)` formats `id:` (optional), `event:`, and `data:` lines terminated by `\n\n` (JSON-encoding `dict` payloads).
* `stream_sse_proxy(request, token_stream, *, on_disconnect=None)` is an `async` generator:
  * Before emitting each token from `token_stream`, checks `await request.is_disconnected()`. If disconnected, breaks immediately without emitting `[DONE]`.
  * Emits `format_sse_frame("token", {"text": token}, event_id=str(idx))` for each token, and `format_sse_frame("done", "[DONE]")` upon normal completion.
  * In `finally:`, calls `token_stream.close()` (if callable) and `on_disconnect()` (if provided) so upstream GPU decode slots are freed immediately on disconnect.

---

## Recommended FDE Reading

* [How does Token Streaming work?](https://outcomeschool.com/blog/how-does-token-streaming-work)
* [How does an LLM Gateway work?](https://outcomeschool.com/blog/llm-gateway)
