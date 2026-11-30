## Bug Hunt: SIGTERM Graceful Drain & Zero-Lost-Job Worker Shutdown

Read `incident.log` and `worker.py`. There are **no `# TODO` stubs**—the worker processes queues cleanly during local tests, yet every Kubernetes/ECS rolling deploy triggers orphaned `PROCESSING` jobs and leaked DB/HTTP sockets.

### Incident Root Causes & Contract (`worker.py`)
Preserve `InMemoryJobQueue` and `ResourceHandle`, and fix `GracefulWorker`:

1. **Signal Handling & Claim Stop (`install_signal_handlers` / `request_shutdown`):**
   * `request_shutdown()` sets an idempotent `threading.Event` so the claim loop immediately stops claiming new `"PENDING"` jobs.
   * `install_signal_handlers(sig: int = signal.SIGTERM)` installs a signal handler (`signal.signal(sig, ...)`) that invokes `self.request_shutdown()`.

2. **Bounded In-Flight Drain + Safe Requeue (`run()`):**
   * Run the claimed job's `handler(job)` in a worker thread (`threading.Thread(..., daemon=True)` + completion `Event`).
   * If `request_shutdown()` occurs while a job is running, wait up to `self.drain_timeout_sec` for the in-flight job to complete cleanly:
     - If it finishes inside `drain_timeout_sec` (without raising), mark `queue.complete(job_id)` and increment `completed`.
     - If it still has not finished after `drain_timeout_sec` (or if `handler` raises), call `queue.requeue(job_id)` back to `"PENDING"`, increment `requeued`, and stop claiming more work.
   * Never leave a claimed job stranded in `"PROCESSING"`.

3. **Guaranteed Single Cleanup (`close()`):**
   * Wrap the `run()` loop in `try ... finally:` and call `self._resource.close()` **exactly once** (tracking `_closed` so repeated calls stay safe).
   * Return `{"completed": completed, "requeued": requeued, "closed": 1}`.
