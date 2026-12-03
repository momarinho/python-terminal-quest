# Provider Fallback Router, Model Circuit Breaker & SSE Token Streaming

Production LLM endpoints cannot depend on a single upstream model API. Rate limits (`429`), transient `503` outages, and client disconnects require explicit fallback routing, circuit breaking, and stream cleanup.

## 1. Errors & Provider `Protocol`

* `ProviderError(RuntimeError)`: carries `provider: str`, `retryable: bool = True`, and `status_code: int | None = None`.
  * **Retryable errors** (`retryable=True`) trip the provider's circuit breaker and trigger fallback to the next route.
  * **Non-retryable caller errors** (`retryable=False`, e.g., HTTP `400`) must re-raise immediately without tripping the breaker or falling back.
* `AllProvidersFailedError(RuntimeError)`: raised when every configured route fails or is skipped due to an open circuit.
* `LlmProvider(Protocol)`: `complete(self, prompt: str) -> str` and `stream_tokens(self, prompt: str) -> Iterator[str]`.
* `ProviderRoute` (frozen dataclass): `name: str`, `client: LlmProvider`.

## 2. Per-Provider Circuit Breaker (`ProviderCircuitBreaker`)

* States: `"CLOSED"`, `"OPEN"`, `"HALF_OPEN"`, driven by injectable `clock: Callable[[], float] = time.monotonic`.
* Validate `failure_threshold >= 1` and `recovery_timeout_sec >= 0` (`ValueError` otherwise).
* In `"CLOSED"`, consecutive retryable failures increment the counter; reaching `failure_threshold` transitions to `"OPEN"` and records `opened_at = clock()`.
* While `"OPEN"`, `allow_request()` returns `False` until `clock() - opened_at >= recovery_timeout_sec`, at which point `state` becomes `"HALF_OPEN"` and `allow_request()` permits a single recovery probe.
* On probe success, `record_success()` resets failures and closes the circuit (`"CLOSED"`). On probe failure, `record_failure()` immediately re-opens (`"OPEN"`) with a refreshed `opened_at`.

## 3. Cascading Completions & Cancellation-Safe SSE Streaming (`ProviderRouter`)

* `complete(prompt: str) -> RoutedCompletion`: iterates routes in priority order, skipping `"OPEN"` circuits and recording `skipped_open_providers`, returning `RoutedCompletion(provider, text, fallback_used, skipped_open_providers)` on first success.
* `format_sse_frame(event: str, data: dict[str, object] | str, event_id: str | None = None) -> str`: emits optional `id: <event_id>\n`, `event: <event>\n`, `data: <json-or-str>\n` (JSON-serialized dicts), ending with `\n\n`.
* `stream_sse(prompt: str, *, is_cancelled: Callable[[], bool] | None = None, on_cancel: Callable[[str], None] | None = None) -> Iterator[str]`:
  * Cascade to the next route **only if** a retryable `ProviderError` happens **before** the first token is yielded.
  * Yield `format_sse_frame("token", {"provider": route.name, "delta": token}, event_id=f"tok-{n}")` for each token, and `format_sse_frame("done", {"provider": route.name, "tokens": n}, event_id="done")` upon normal completion.
  * If a `ProviderError` happens mid-stream after emitting tokens, record failure on the breaker and yield `format_sse_frame("error", {"provider": route.name, "message": str(exc)}, event_id="err")` instead of silently switching providers mid-sentence.
  * If `is_cancelled()` returns `True` or the consumer closes the generator early (`GeneratorExit`), invoke `on_cancel(route.name)` (if provided) and **always** close the upstream iterator in `finally:`.
