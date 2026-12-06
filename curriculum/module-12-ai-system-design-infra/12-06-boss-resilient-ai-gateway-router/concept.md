# Boss: End-to-End Multi-Provider Resilient AI Gateway & Serving Router

Integrate every production AI infrastructure pattern from Module 12 across three cohesive modules: `ledger.py`, `router.py`, and `gateway.py`.

---

## 1. `ledger.py` — Scrubbing, Rate Limiting & `Decimal` Cost Ledger

* `estimate_tokens(text)`: `0` for empty, `math.ceil(len(text) / 4)` otherwise.
* `scrub_pii(text)`: redacts `Bearer <token>` (`Bearer [TOKEN_REDACTED]`), API keys (`sk-`, `AIza`, `ghp_` -> `[API_KEY_REDACTED]`), emails (`[EMAIL_REDACTED]`), and CPF/SSN (`[GOV_ID_REDACTED]`).
* `calculate_cost_usd(input_tokens, output_tokens, pricing)`: raises `ValueError` on negative counts; returns exact `Decimal` quantized to `0.000001` (`ROUND_HALF_UP`).
* `TenantRateLimiter(max_requests, window_seconds, *, clock=time.monotonic)`: thread-safe sliding-window limiter raising `RateLimitExceededError` when `len(bucket) >= max_requests` after evicting timestamps `<= now - window_seconds`.
* `CostLedger(tenant_cap_usd)`: thread-safe cumulative `Decimal` ledger with `spent(tenant_id)`, `check_budget(tenant_id, estimated_cost_usd, max_request_cost_usd=None)` raising `BudgetExceededError`, and `record_spend(tenant_id, amount_usd)`.

---

## 2. `router.py` — Circuit Breaker, Endpoints & SSE Framing

* `ProviderEndpoint(name, client, pricing, connect_timeout_sec=2.0, read_timeout_sec=15.0)`
* `ProviderCircuitBreaker(failure_threshold=2, recovery_timeout_sec=30.0, half_open_max_calls=1, clock=time.monotonic)`:
  * Thread-safe `CLOSED -> OPEN -> HALF_OPEN` state machine.
  * Never holds `self._lock` across `fn()`; raises `CircuitOpenError` when `OPEN` or when `HALF_OPEN` probe slots are exhausted.
* `format_sse_frame(event, data, event_id=None)` and `close_stream(stream)`.

---

## 3. `gateway.py` — `ResilientAiGateway`

* `complete(tenant_id, system_prompt, history, current_query, *, max_output_tokens=256, idempotency_key=None) -> GatewayResponse`:
  1. Scrub all prompt segments into `scrubbed_messages` and compute a SHA-256 `payload_hash` over `(tenant_id, messages, max_output_tokens)`.
  2. If `idempotency_key` is set and cached (within `idempotency_ttl_sec`): raise `IdempotencyConflictError` on `payload_hash` mismatch, or return cached `GatewayResponse` with `idempotency_hit=True` (incrementing `metrics().idempotency_hits` without re-charging rate limit or USD ledger).
  3. Enforce `rate_limiter.check_and_record(tenant_id)`.
  4. Cascade through `endpoints`: check `cost_ledger.check_budget(...)`, invoke via `breaker.call(...)` passing `connect_timeout=ep.connect_timeout_sec` and `read_timeout=ep.read_timeout_sec`. Skip `CircuitOpenError` and retryable `ProviderCallError`; fail fast on `ProviderCallError(retryable=False)`.
  5. On success: record `Decimal` spend, store idempotency entry if `idempotency_key` is set, update `GatewayMetrics`, and return `GatewayResponse`. Raise `NoAvailableProviderError` if all endpoints fail or are `OPEN`.
* `stream_completion(tenant_id, system_prompt, history, current_query, *, max_output_tokens=256, is_disconnected=None) -> Iterator[str]`:
  * Scrubs inputs, enforces rate limit, cascades to the first available endpoint (checking budget and breaker), yields `format_sse_frame("token", {"text": tok, "provider": ep.name}, event_id=str(idx))` until `is_disconnected()` returns `True`, emits `format_sse_frame("done", "[DONE]")` on normal completion, records `Decimal` spend, and always closes the upstream stream in `finally:`.

---

## Recommended FDE Reading

* [How does an LLM Gateway work?](https://outcomeschool.com/blog/llm-gateway)
* [Prefill vs Decode: LLM Inference Optimization](https://outcomeschool.com/blog/prefill-vs-decode-llm-inference-optimization)
