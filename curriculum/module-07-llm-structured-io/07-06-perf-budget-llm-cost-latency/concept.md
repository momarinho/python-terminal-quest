# Perf Budget: Optimizing LLM Cost (USD) & p95 Latency Under Outages

Inspect `gateway_optimizer.py`. There are **no `# TODO` stubs**—the baseline gateway produces answers on small single-request checks, but under realistic multi-turn traffic with repeated tenant queries and intermittent primary provider outages, it blows both the **USD budget** and the **p95 latency SLA**.

## Why the Baseline Fails Production Budgets (FDE Latency & Cost Lens)

1. **Unbounded History Inflation & Prefill TTFT Bloat:** Sending full conversation `history` without trimming to `req.max_input_tokens` forces every stateless request to re-pay input token fees and bloat the compute-bound *prefill* phase, inflating Time to First Token (TTFT) and worsening *Lost in the Middle* degradation. Keeping the static `system_prompt` first, trimmed history in the middle, and volatile `query` last also follows exact-prefix prompt ordering (where provider KV cache reads can save ~90% over uncached input tokens vs. ~1.25× cache writes).
2. **Missing Tenant-Isolated Exact Response Cache:** Repeated identical queries within `cache_ttl_sec` hit the upstream provider every single time instead of returning a cached response at `$0.000000` cost and `0.5` ms latency. Isolating cache keys by `tenant_id` (plus the exact trimmed prompt and `max_output_tokens`) delivers deterministic hits without cross-tenant data leakage or semantic-cache false positives.
3. **Retry Storm Without Circuit Breaking:** Retrying a failing `primary` backend multiple times per request without a Circuit Breaker pays repeated timeout penalties on every call during an outage, destroying `p95_latency_ms`. A fast-fail breaker isolates degraded providers after bounded failures and shifts traffic straight to `fallback` until `recovery_timeout_sec` elapses.

## Behavioral Contracts & Invariants (`gateway_optimizer.py`)

### 1. Preserved Public Types & Signatures

* Keep `ChatMessage`, `BackendResponse`, `TransientBackendError`, `BudgetExceededError`, `LlmBackend`, `GatewayRequest`, `GatewayResult`, `GatewayStats` (including `p95_latency_ms()`), and `estimate_tokens(text: str) -> int` signatures and fields intact.
* `OptimizedGateway(primary: LlmBackend, fallback: LlmBackend, *, cache_ttl_sec: float = 60.0, failure_threshold: int = 2, recovery_timeout_sec: float = 30.0, clock: Callable[[], float] = time.monotonic)`
  * Validates `failure_threshold >= 1` (`ValueError` otherwise) and exposes `@property stats -> GatewayStats`.
  * `handle(req: GatewayRequest) -> GatewayResult`: executes trimming, cache lookup, circuit-broken routing, and stats accounting.

### 2. Trimming, Tenant-Isolated Caching & Failover Invariants

* **Mandatory-Segment & Recency Trimming Invariant:** Reserve `estimate_tokens` capacity for `req.system_prompt` and `req.query` first (raising `BudgetExceededError` if they alone exceed `req.max_input_tokens`). Allocate remaining input token headroom to `req.history` turns from **newest to oldest**, then restore chronological `[system, *kept_history, user]` order.
* **Tenant-Isolated TTL Cache Contract:**
  * Cache entries must be scoped so responses never leak across `tenant_id` values or collide when `system_prompt`, trimmed `history`, `query`, or `max_output_tokens` differs.
  * When a matching entry is still fresh under `clock` (elapsed time since storage is strictly less than `cache_ttl_sec`), bypass both backends, return `GatewayResult` with `cost_usd=Decimal("0.000000")`, `latency_ms=0.5`, `cache_hit=True` (preserving cached `provider`, `text`, `input_tokens`, and `output_tokens`), and increment `stats.cache_hits`, `stats.total_requests`, and `stats.latencies_ms`.
* **Single-Attempt Failover & Circuit Breaker Invariant:**
  * Replace multi-retry loops on `primary` with a `CLOSED -> OPEN -> HALF_OPEN` breaker driven by `failure_threshold`, `recovery_timeout_sec`, and `clock`.
  * Attempt `primary` at most once per request when the breaker permits (`CLOSED` or recovery-elapsed `HALF_OPEN`); on success, reset failures (`CLOSED`).
  * On `TransientBackendError`, record the failure on the breaker and fail over immediately to `fallback`, accumulating observed latencies (`exc.latency_ms + fallback_response.latency_ms`).
  * While `OPEN` (before `recovery_timeout_sec` elapses), skip `primary` completely and route straight to `fallback`.
* **Exact `Decimal` Accounting Invariant:** Compute request cost from `input_tokens` and `response.output_tokens` using the serving backend's `input_per_1k` and `output_per_1k` rates (per 1,000 tokens), quantized to `Decimal("0.000001")` (`ROUND_HALF_UP`). Record every handled request in `stats.total_requests`, `stats.total_cost_usd`, and `stats.latencies_ms`.

## Recommended FDE Reading

* [Prompt caching — Claude Platform Docs](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
* [Effective context engineering for AI agents — Anthropic](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents)
* [How does Prompt Caching work?](https://outcomeschool.com/blog/how-does-prompt-caching-work)
