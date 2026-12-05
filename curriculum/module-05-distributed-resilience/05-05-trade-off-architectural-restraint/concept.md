## Trade-Off Quiz: Architectural Restraint & Blast Radius Analysis

Senior distributed-systems engineering is defined as much by **what you choose NOT to deploy** as by the resilience patterns you implement. Every queue, broker, microservice, and circuit breaker adds operational failure modes and widens your debugging surface.

### 1. When NOT to Add Redis + Celery
* **The trap:** Reaching for Redis + Celery for every asynchronous email, PDF export, or webhook at 5–50 jobs/minute.
* **The reality:** Adding a separate broker creates a **second stateful dependency** to monitor, back up, secure, and keep consistent with your primary database (reintroducing dual-write hazards). When you already run PostgreSQL/SQLite, a **Transactional Outbox** (`PENDING` table + `FOR UPDATE SKIP LOCKED` or an async relay loop) gives you ACID durability, ordering, and retries with zero extra infrastructure.
* **When Celery/Redis *is* justified:** High-throughput fan-out (thousands of tasks/sec), cross-language workers, dedicated rate-limited worker fleets, or isolated GPU/CPU queues.

### 2. When NOT to Split into Microservices
* Replacing an in-process Python call inside an ACID transaction with an HTTP/gRPC hop trades microsecond local calls for network tail latency, partial timeouts, version skew, and Saga/Outbox overhead. Fix logical boundaries inside a **modular monolith** first.

### 3. When NOT to Use a Circuit Breaker (& Sizing Blast Radius)
* **Never share one global breaker across independent tenants or providers:** If Tenant A's webhook URL returns `500`s and trips a global breaker, healthy Tenant B gets `CircuitOpenError` too—you just turned a single-tenant failure into a **fleet-wide outage**.
* **Never wrap your primary database without a degraded fallback:** Fast-failing the only store your app needs turns a 1-second connection blip into a 30-second self-inflicted blackout.
* **Protect DLQ retry budgets:** When a scoped breaker *is* `OPEN`, skip delivery without incrementing outbox `attempts` so transient outages don't falsely quarantine healthy events into `DEAD_LETTER`.

### 4. FDE Field-Delivery: Baselines, Deterministic Restraint & Shadow/Wave-1 Rollouts
When a client asks for "self-healing AI agents" or distributed queues to fix dropped webhooks, apply Forward-Deployed Engineering discipline before writing infrastructure:
* **Qualify requirements & measure a baseline first:** Capture current delivery rate, p95 latency, duplicate/DLQ rate, and manual ops cost before proposing queues or LLM triage.
* **Prefer deterministic SQL/state machines over agents:** A deterministic PostgreSQL Outbox + `CircuitBreaker` solves relay reliability with predictable sub-10ms overhead, whereas inserting an autonomous agent into request-path retries inflates latency, USD cost, and debugging ambiguity.
* **Roll out via shadow mode & narrow Wave-1 slices:** Start with 1 low-risk pilot tenant or read-only shadow runs governed by pre-agreed numeric rollback triggers (e.g., DLQ rate, p95 latency ceiling, manual replay fallback).
