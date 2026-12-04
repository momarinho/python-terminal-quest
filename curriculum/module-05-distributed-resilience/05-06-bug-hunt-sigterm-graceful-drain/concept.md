## Bug Hunt: SIGTERM Graceful Drain & Zero-Lost-Job Worker Shutdown

Read `incident.log` and `worker.py`. There are **no `# TODO` stubs**—the worker passes naive happy-path runs locally, yet every Kubernetes/ECS rolling deploy leaves orphaned `PROCESSING` jobs and leaked DB/HTTP handles.

### Incident Root Causes & Contract (`worker.py`)
Preserve `InMemoryJobQueue` and `ResourceHandle`, and fix `GracefulWorker`:

1. **Signal Handling & Claim Stop (`install_signal_handlers` / `request_shutdown`)**:
   * `request_shutdown()` sets an idempotent `threading.Event` so the claim loop immediately stops claiming new `"PENDING"` jobs.
   * `install_signal_handlers(sig: int = signal.SIGTERM)` registers a signal handler (`signal.signal(sig, ...)`) that invokes `self.request_shutdown()`.

2. **Bounded In-Flight Drain + Safe Requeue (`run()`)**:
   * Execute each claimed job's `handler(job)` on a worker thread (`threading.Thread(..., daemon=True)`) paired with a completion `threading.Event`.
   * **Avoid the unbounded wait trap:** Never call `done_event.wait()` without a `timeout` before checking `_shutdown_event`. Doing so blocks until the entire job finishes (for example, hanging for `0.40s` on a slow job) and completely ignores `drain_timeout_sec` when shutdown triggers mid-job. Instead, wait in short timed slices while neither `done_event` nor `_shutdown_event` is set, then bound any post-shutdown wait to `self.drain_timeout_sec`.
   * If `request_shutdown()` fires while a job is running, wait up to `self.drain_timeout_sec` for the in-flight job to finish:
     * If it finishes within `drain_timeout_sec` without raising, call `queue.complete(job_id)` and increment `completed`.
     * If it is still running after `drain_timeout_sec` (or if `handler` raises), call `queue.requeue(job_id)` back to `"PENDING"`, increment `requeued`, and stop claiming further work.
   * Never leave a claimed job stranded in `"PROCESSING"`.

3. **Guaranteed Single Cleanup (`close()`)**:
   * Wrap `run()` in `try ... finally:` and call `self._resource.close()` **exactly once** (even across repeated invocations or handler exceptions).
   * Return `{"completed": completed, "requeued": requeued, "closed": 1}`.
