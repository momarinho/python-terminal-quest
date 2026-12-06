# Production LLM Gateway: Fallback Cascade, Rate Limiting & Decimal Cost Ledger

An LLM Gateway is the control plane sitting between application services and upstream model providers. Without it, every microservice duplicates API keys, leaks customer PII into third-party logs, suffers silent `float` rounding drift on billing, and crashes whenever a primary provider returns HTTP `429` or `503`.

---

## 1. Pre-Egress PII Scrubbing & Exact `Decimal` Accounting

1. **Zero-trust prompt scrubbing:** Redact sensitive tokens across **all** prompt segments (`system_prompt`, `history`, and `current_query`) before counting tokens or calling any provider:
   * `Bearer <token>` -> `Bearer [TOKEN_REDACTED]` (case-insensitive `Bearer` prefix)
   * API keys (`sk-...`, `AIza...`, `ghp_...` with 8+ suffix characters) -> `[API_KEY_REDACTED]`
   * Email addresses -> `[EMAIL_REDACTED]`
   * CPF (`XXX.XXX.XXX-XX`) and SSN (`XXX-XX-XXXX`) -> `[GOV_ID_REDACTED]`
2. **Deterministic token & USD math:**
   * `estimate_tokens(text)` returns `0` for empty strings and `math.ceil(len(text) / 4)` otherwise.
   * `calculate_cost_usd(input_tokens, output_tokens, pricing)` computes `(Decimal(input_tokens) * pricing.input_per_1k + Decimal(output_tokens) * pricing.output_per_1k) / Decimal(1000)` quantized to `Decimal("0.000001")` using `ROUND_HALF_UP`. Negative token counts must raise `ValueError`.

---

## 2. Per-Tenant Rate Limiting & `CostLedger`

* **`TenantRateLimiter(max_requests, window_seconds, clock=time.monotonic)`:**
  * Tracks per-tenant request timestamps in a bounded `deque[float]` guarded by a `threading.Lock`.
  * `check_and_record(tenant_id)` evicts timestamps `<= now - window_seconds`. If `len(bucket) >= max_requests`, it raises `RateLimitExceededError`; otherwise it appends `now`.
* **`CostLedger(tenant_cap_usd)`:**
  * Tracks cumulative `Decimal` USD spend per `tenant_id` (starting at `Decimal("0.000000")`), guarded by a `threading.Lock`.
  * `check_budget(tenant_id, estimated_cost_usd, max_request_cost_usd=None)` raises `BudgetExceededError` if `max_request_cost_usd is not None and estimated_cost_usd > max_request_cost_usd`, or if `spent(tenant_id) + estimated_cost_usd > tenant_cap_usd`.
  * `record_spend(tenant_id, amount_usd)` adds `amount_usd` (quantized to `0.000001`), updates the tenant total, and returns the new `Decimal` total.

---

## 3. Ordered Provider Fallback Cascade

`LlmGateway.complete(tenant_id, system_prompt, history, current_query, *, max_output_tokens=256) -> GatewayCompletion` executes:

1. Scrub `system_prompt`, `history`, and `current_query` into `scrubbed_messages`.
2. Enforce `rate_limiter.check_and_record(tenant_id)`.
3. Compute `input_tokens = sum(estimate_tokens(m.content) for m in scrubbed_messages)`.
4. Iterate over `routes` in order:
   * Compute worst-case `estimated_cost = calculate_cost_usd(input_tokens, max_output_tokens, route.pricing)` and call `cost_ledger.check_budget(tenant_id, estimated_cost, max_request_cost_usd)`.
   * Call `route.client.complete(scrubbed_messages, max_output_tokens)`.
   * If `ProviderError` is raised with `retryable=False` (e.g., `400`, `401`, `403`), **fail fast** by re-raising immediately.
   * If `ProviderError` is raised with `retryable=True` (e.g., `429`, `503`), continue to the next route.
   * On success, compute actual `cost_usd = calculate_cost_usd(input_tokens, usage.output_tokens, route.pricing)`, call `cost_ledger.record_spend(tenant_id, cost_usd)`, and return `GatewayCompletion(provider=route.name, text=usage.text, input_tokens=input_tokens, output_tokens=usage.output_tokens, cost_usd=cost_usd, fallback_used=(idx > 0), scrubbed_messages=scrubbed_messages)`.
5. If every route fails with a retryable `ProviderError`, raise `AllProvidersFailedError`.

---

## Recommended FDE Reading

* [How does an LLM Gateway work?](https://outcomeschool.com/blog/llm-gateway)
* [What is LLM Routing? How to Send Each Query to the Right LLM](https://outcomeschool.com/blog/llm-routing)
