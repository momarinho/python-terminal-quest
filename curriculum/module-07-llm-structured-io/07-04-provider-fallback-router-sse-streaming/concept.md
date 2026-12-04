# Provider Fallback Router, Model Circuit Breaker & SSE Token Streaming

Production LLM endpoints cannot depend on a single upstream model API. Rate limits (`429`), transient `503` outages, slow decode phases, and client disconnects require explicit fallback routing, circuit breaking, and cancellation-safe SSE streaming.

## FDE Routing, Latency & Streaming Framing

* **Why Streaming Collapses Perceived Latency:** End-to-end latency equals `TTFT + (output_tokens - 1) * TPOT`. Because decode generates tokens sequentially (memory-bandwidth-bound, e.g., `25 ms` TPOT ≈ `40 tok/s`), buffering a 200-token answer forces the user to wait ~5 seconds. Streaming over HTTP `Content-Type: text/event-stream` (`data: <json>\n\n` frames and a terminal completion frame) drops user-perceived wait to **TTFT**, with automatic reconnect semantics and plain HTTP proxy compatibility compared to WebSockets (which are only needed for true bidirectional messaging mid-generation).
* **Routing Budgets & Fallback Trade-Offs:** Frontier and small models can differ by ~30× in output token price (`$15` vs. `$0.50` per 1M tokens). Keep routing overhead under 10% of target LLM latency (rules in μs, classifiers in ms, small router `<200 ms`—never route with a frontier model), classify on difficulty/intent rather than query length alone (`"Prove X"` is short yet hard; `"Summarize email"` is long yet easy), and skip a dedicated router altogether when traffic is low or uniform.
* **Outage Isolation Without Mid-Stream Corruption:** Pairing ordered routes with a per-provider circuit breaker skips dead providers immediately instead of paying timeout latency on every request. In streaming mode, cascading fallback is safe **only before** the first token is emitted; once tokens reach the client, mid-stream faults must emit an explicit `error` event instead of splicing two models together.

## Behavioral Contracts & Invariants (`provider_router.py`)

### 1. Errors & Provider Ports

* `CircuitState = Literal["CLOSED", "OPEN", "HALF_OPEN"]`
* `ProviderError(RuntimeError)`: `__init__(self, provider: str, message: str, *, retryable: bool = True, status_code: int | None = None)`.
  * **Fault Classification Invariant:** Retryable upstream errors (`retryable=True`) count toward the provider's circuit breaker and permit fallback to subsequent routes. Non-retryable caller errors (`retryable=False`, such as `400`) must propagate immediately without tripping the breaker or trying fallback routes.
* `AllProvidersFailedError(RuntimeError)`: raised when every configured route fails with retryable errors or is skipped due to an open circuit.
* `LlmProvider(Protocol)`: `complete(self, prompt: str) -> str` and `stream_tokens(self, prompt: str) -> Iterator[str]`.
* `ProviderRoute(name: str, client: LlmProvider)` (frozen dataclass).
* `RoutedCompletion(provider: str, text: str, fallback_used: bool, skipped_open_providers: list[str])` (frozen dataclass).

### 2. Per-Provider Circuit Breaker

* `ProviderCircuitBreaker(*, failure_threshold: int = 2, recovery_timeout_sec: float = 30.0, clock: Callable[[], float] = time.monotonic)`
  * **Configuration Invariants:** `failure_threshold >= 1` and `recovery_timeout_sec >= 0` (`ValueError` otherwise).
  * **State Machine Invariants:**
    * Starts `"CLOSED"`. Consecutive failures increment the failure count; reaching `failure_threshold` transitions `.state` to `"OPEN"`.
    * While `"OPEN"`, `allow_request()` returns `False` until at least `recovery_timeout_sec` has elapsed on `clock`, at which point `.state` becomes `"HALF_OPEN"` and `allow_request()` permits probing.
    * `record_success()` resets the failure count and returns `.state` to `"CLOSED"`.
    * `record_failure()` from `"HALF_OPEN"` immediately returns `.state` to `"OPEN"` with a fresh recovery window starting at the current `clock()` timestamp.

### 3. Cascading Completions & Cancellation-Safe SSE Streaming

* `format_sse_frame(event: str, data: dict[str, object] | str, event_id: str | None = None) -> str`
  * Formats an SSE frame containing optional `id: <event_id>\n`, `event: <event>\n`, and `data: <line>\n` lines (JSON-serializing `dict` payloads), terminated by a blank line (`\n\n`).
* `ProviderRouter(routes: Sequence[ProviderRoute], *, failure_threshold: int = 2, recovery_timeout_sec: float = 30.0, clock: Callable[[], float] = time.monotonic)`
  * Requires a non-empty `routes` sequence (`ValueError` otherwise). `breaker_state(provider_name: str) -> CircuitState` exposes each route's current breaker state.
  * `complete(prompt: str) -> RoutedCompletion`
    * Evaluates routes in configured order, skipping routes whose breaker denies requests and recording their names in `skipped_open_providers`.
    * Records successes/failures on each route's breaker, cascades on retryable `ProviderError`, propagates non-retryable `ProviderError` immediately, and raises `AllProvidersFailedError` if no route succeeds. `fallback_used` is `True` iff a route after index `0` served the completion.
  * `stream_sse(prompt: str, *, is_cancelled: Callable[[], bool] | None = None, on_cancel: Callable[[str], None] | None = None) -> Iterator[str]`
    * **Pre-Token Fallback Invariant:** Cascading to the next open-allowed route is permitted **only** if a retryable `ProviderError` occurs before the first token is pulled from the upstream iterator. Non-retryable `ProviderError` propagates immediately; if all routes fail or are open, raise `AllProvidersFailedError`.
    * **SSE Frame Contracts:**
      * Token frame: `event: "token"`, `data: {"provider": <route_name>, "delta": <token>}`, `event_id: f"tok-{n}"` (`1`-indexed).
      * Completion frame: on normal exhaustion, record breaker success and emit `event: "done"`, `data: {"provider": <route_name>, "tokens": <n>}`, `event_id: "done"`.
      * Mid-stream fault frame: on `ProviderError` after yielding at least one token, record breaker failure, emit `event: "error"`, `data: {"provider": <route_name>, "message": str(exc)}`, `event_id: "err"`, and stop without falling back to another provider.
    * **Cancellation & Resource Cleanup Invariant:** If `is_cancelled()` returns `True` or the consumer closes the generator (`GeneratorExit`), invoke `on_cancel(<route_name>)` once (when provided) and guarantee the upstream token iterator's `.close()` method (if present) is called before exiting.

## Recommended FDE Reading

* [Structured model outputs — OpenAI API](https://developers.openai.com/api/docs/guides/structured-outputs)
* [Structured outputs — Claude Platform Docs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)
* [How does Token Streaming work?](https://outcomeschool.com/blog/how-does-token-streaming-work)
