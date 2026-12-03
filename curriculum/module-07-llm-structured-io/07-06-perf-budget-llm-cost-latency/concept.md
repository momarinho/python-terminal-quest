# Perf Budget: Optimizing LLM Cost (USD) & p95 Latency Under Outages

Inspect `gateway_optimizer.py`. There are **no `# TODO` stubs**—the gateway produces answers on small single-request checks, but under realistic multi-turn traffic with repeated tenant queries and intermittent primary provider outages, it blows both the **USD budget** and the **p95 latency SLA**.

## Why the Baseline Fails Production Budgets

1. **Unbounded History Inflation:** Sending full conversation `history` without trimming to `req.max_input_tokens` pays unnecessary input token fees on every turn.
2. **Missing Tenant-Isolated Response Cache:** Repeated identical queries within `cache_ttl_sec` hit the upstream provider every single time instead of returning a cached response at `$0.000000` cost and `0.5` ms latency.
3. **Retry Storm Without Circuit Breaking:** Retrying a failing `primary` backend multiple times per request without a Circuit Breaker pays repeated timeout penalties on every call during an outage, destroying `p95_latency_ms`.

## Contracts to Preserve & Optimize (`gateway_optimizer.py`)

* Keep `ChatMessage`, `BackendResponse`, `TransientBackendError`, `BudgetExceededError`, `LlmBackend`, `GatewayRequest`, `GatewayResult`, and `GatewayStats` signatures and fields intact.
* `OptimizedGateway(primary, fallback, *, cache_ttl_sec=60.0, failure_threshold=2, recovery_timeout_sec=30.0, clock=time.monotonic)`:
  1. **Trimming:** Reserve tokens (`math.ceil(len(text) / 4)`) for `system_prompt` and `query` first (raising `BudgetExceededError` if they exceed `req.max_input_tokens`), then fill remaining token budget with `history` from newest to oldest before restoring chronological order.
  2. **Tenant-Isolated TTL Cache:** Key the cache by `(req.tenant_id, req.system_prompt, tuple((m.role, m.content) for m in trimmed_history), req.query, req.max_output_tokens)` so tenants never share cached responses. On hit before `cache_ttl_sec` expires (`clock() - cached_at < cache_ttl_sec`), return `GatewayResult` with `cost_usd=Decimal("0.000000")`, `latency_ms=0.5`, `cache_hit=True`, and increment `stats.cache_hits`.
  3. **Fast-Fail Circuit Breaker + Immediate Fallback:** Attempt `primary` at most once per request when its breaker (`CLOSED`/`HALF_OPEN`) allows; on `TransientBackendError` (`exc.latency_ms`), record the failure on the breaker and fail over immediately to `fallback`, summing the observed backend latencies. Once `failure_threshold` failures open the circuit (`OPEN` for `recovery_timeout_sec`), skip `primary` directly and route straight to `fallback` until the recovery window elapses.
  4. **Exact `Decimal` Cost Accounting:** Compute `((Decimal(input_tokens) * backend.input_per_1k + Decimal(resp.output_tokens) * backend.output_per_1k) / Decimal(1000)).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)` and track `total_cost_usd` and `latencies_ms` on `stats`.
