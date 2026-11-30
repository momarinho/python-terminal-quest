from __future__ import annotations

import signal
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field


@dataclass
class ResourceHandle:
    """Tracked DB/HTTP pool resource that must close cleanly on worker exit."""

    closed: bool = False
    close_calls: int = 0

    def close(self) -> None:
        self.closed = True
        self.close_calls += 1


@dataclass
class InMemoryJobQueue:
    """Simple in-memory job queue tracking PENDING -> PROCESSING -> COMPLETED."""

    _jobs: list[dict[str, object]] = field(default_factory=list)

    def enqueue(self, job_id: str, payload: dict[str, object] | None = None) -> None:
        self._jobs.append(
            {
                "id": job_id,
                "payload": dict(payload or {}),
                "status": "PENDING",
            }
        )

    def claim_next(self) -> dict[str, object] | None:
        for job in self._jobs:
            if job["status"] == "PENDING":
                job["status"] = "PROCESSING"
                return dict(job)
        return None

    def complete(self, job_id: str) -> None:
        for job in self._jobs:
            if job["id"] == job_id:
                job["status"] = "COMPLETED"
                return

    def requeue(self, job_id: str) -> None:
        for job in self._jobs:
            if job["id"] == job_id:
                job["status"] = "PENDING"
                return

    def status_of(self, job_id: str) -> str:
        for job in self._jobs:
            if job["id"] == job_id:
                return str(job["status"])
        raise KeyError(f"Unknown job_id: {job_id}")


class GracefulWorker:
    """Background worker supporting SIGTERM drain, safe requeue, and single close()."""

    def __init__(
        self,
        queue: InMemoryJobQueue,
        handler: Callable[[dict[str, object]], None],
        resource: ResourceHandle,
        *,
        drain_timeout_sec: float = 0.15,
    ) -> None:
        self._queue = queue
        self._handler = handler
        self._resource = resource
        self.drain_timeout_sec = drain_timeout_sec
        self._shutdown_event = threading.Event()
        self._closed = False

    def request_shutdown(self) -> None:
        self._shutdown_event.set()

    def _on_signal(self, _signum: int, _frame: object) -> None:
        self.request_shutdown()

    def install_signal_handlers(self, sig: int = signal.SIGTERM) -> None:
        signal.signal(sig, self._on_signal)

    def _close_once(self) -> None:
        if not self._closed:
            self._resource.close()
            self._closed = True

    def _execute_with_drain(self, job: dict[str, object]) -> bool:
        done_event = threading.Event()
        errors: list[Exception] = []

        def _exec() -> None:
            try:
                self._handler(job)
            except Exception as exc:
                errors.append(exc)
            finally:
                done_event.set()

        thread = threading.Thread(target=_exec, daemon=True)
        thread.start()

        while not done_event.is_set() and not self._shutdown_event.is_set():
            done_event.wait(timeout=0.005)

        if not done_event.is_set():
            deadline = time.monotonic() + max(0.0, self.drain_timeout_sec)
            while not done_event.is_set():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                done_event.wait(timeout=remaining)

        return done_event.is_set() and not errors

    def run(self) -> dict[str, int]:
        completed = 0
        requeued = 0

        try:
            while not self._shutdown_event.is_set():
                job = self._queue.claim_next()
                if job is None:
                    break

                job_id = str(job["id"])
                if self._execute_with_drain(job):
                    self._queue.complete(job_id)
                    completed += 1
                else:
                    self._queue.requeue(job_id)
                    requeued += 1
                    break
        finally:
            self._close_once()

        return {"completed": completed, "requeued": requeued, "closed": 1}
