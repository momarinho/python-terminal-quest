## Briefing: Distributed Resilience, Workers & Graceful Shutdown

In single-process scripts, a function call either succeeds or raises in-memory. Across networks, queues, and rolling container deployments, **partial failure is the normal operating state**: packets drop after the server already charged a card, message brokers go unreachable right after your SQL `COMMIT`, and Kubernetes sends `SIGTERM` mid-job.

### 1. Retries, Jitter & Idempotency (AWS Builders' Library)
* **Why naive retries amplify outages:** When a downstream dependency slows down, immediate or fixed-interval retries synchronize across all callers into a **retry storm** (thundering herd). Always pair **bounded exponential backoff** with **jitter** and cap total attempts.
* **Why retries require idempotency:** A read timeout after sending `POST /charges` means *you do not know* whether the server executed the mutation. Clients send a unique `Idempotency-Key`; the server hashes the canonical payload with **SHA-256** and:
  * Replays the stored response if `(key, payload_hash)` matches.
  * Raises a **conflict error** if the same key is reused with a *different* payload hash.

### 2. Solving the Dual-Write Problem: Transactional Outbox
Calling `db.commit()` and then `broker.publish()` is a classic **dual-write bug**: if the broker times out or the pod crashes between those two steps, your database changed state while downstream consumers never received the event.

The **Transactional Outbox** pattern fixes this by persisting both the domain record (e.g., `invoices`) and an `outbox_events` row (`status = 'PENDING'`) inside the **same ACID database transaction**. A separate relay polls `PENDING` rows and delivers them **at-least-once**, which means consumers must also be idempotent and protect webhooks with **constant-time HMAC-SHA256** verification + replay windows.

### 3. Circuit Breakers & Lock Discipline
When a downstream API is failing, retrying every request wastes worker threads and retry budgets. A **Circuit Breaker** (`CLOSED` -> `OPEN` -> `HALF_OPEN`) trips `OPEN` after consecutive failures, fast-fails during a cooldown window, and permits controlled probe calls in `HALF_OPEN`.
* **Critical rule:** Acquire `threading.Lock` *only* to read/mutate breaker state, and **release the lock before executing external I/O** so concurrent threads never block behind one hung socket.

### 4. Factor IX Disposability & `SIGTERM` Graceful Drain
Twelve-Factor apps treat worker processes as **disposable**: fast to start and graceful to shut down. On `SIGTERM`:
1. Immediately **stop claiming** new jobs from the queue.
2. Wait up to a **bounded drain timeout** for any in-flight job to finish.
3. If the drain window expires, **requeue** the job safely back to `PENDING` (never leave it stranded in `PROCESSING`).
4. Guarantee connection/pool `close()` runs exactly once in `finally:`.
