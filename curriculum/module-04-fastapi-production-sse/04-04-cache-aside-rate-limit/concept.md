## Cache-Aside (TTL & Invalidation) & Sliding-Window Rate Limiting

Low-latency FastAPI APIs protect upstream databases with two defensive layers: **cache-aside reads** and **sliding-window rate limiting**.

### 1. Cache-Aside, TTL & Explicit Write Invalidation
1. **Read path (`GET /products/{sku}`):** Inject `response: Response` in FastAPI so the handler sets `response.headers["X-Cache"] = "HIT"` or `"MISS"`. Check the cache (`cache.get(f"product:{sku}")`): on hit -> parse cached `ProductRecord` JSON (`X-Cache: HIT`); on miss -> read `repo.get_by_sku(sku)` (raising `404` if `None`), serialize `{"sku": ..., "name": ..., "price_cents": ...}`, store via `cache.set(..., ttl_seconds=cache_ttl_seconds)`, and set `X-Cache: MISS`.
2. **Write path (`PUT /products/{sku}`):** Accept `PriceUpdate` (`price_cents > 0`), update repo (`404` if missing), then **explicitly invalidate** (`cache.delete(f"product:{sku}")`) so subsequent reads never serve stale prices until TTL expires.
3. **Cache Stampede note:** When hot keys expire simultaneously, jitter TTLs or use a single-flight lock so only one worker queries the database.

### 2. Sliding-Window Rate Limiting (`429 + Retry-After`)
Fixed-minute buckets allow 2x bursts across minute boundaries (`00:59` + `01:00`). A **sliding window** tracks exact event timestamps per client within `(now - window_seconds, now]`:
- Extract client key from the `X-Client-ID` header (defaulting to `"anon"` when omitted).
- Evict timestamps `<= now - window_seconds` from the client's `deque`.
- When `len(events) >= limit`: compute `retry_after = max(1, math.ceil((events[0] + window_seconds) - now))` and raise `HTTPException(status_code=429, detail="Rate limit exceeded", headers={"Retry-After": str(retry_after)})`.

### Challenge
`InMemoryRedisCache` in `cache.py` (`get`, `set`, `delete` with virtual `clock` TTL eviction) is **pre-provided** so you can focus on:
1. `SlidingWindowRateLimiter.allow(client_key)` in `rate_limiter.py` returning `(allowed, retry_after_seconds)`.
2. `create_app` in `app.py` wiring `GET /products/{sku}` and `PUT /products/{sku}` with rate limiting, `X-Cache: HIT | MISS`, `404` on missing SKU, and `cache.delete` on update.
