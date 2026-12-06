from __future__ import annotations

import signal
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
    """Background worker processing queue jobs with configurable drain timeout."""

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
        self._stopping = False

    def request_shutdown(self) -> None:
        self._stopping = True

    def install_signal_handlers(self, sig: int = signal.SIGTERM) -> None:
        signal.signal(sig, signal.SIG_IGN)

    def run(self) -> dict[str, int]:
        completed = 0
        requeued = 0
        while True:
            job = self._queue.claim_next()
            if job is None:
                break
            if self._stopping:
                break
            self._handler(job)
            self._queue.complete(str(job["id"]))
            completed += 1

        return {"completed": completed, "requeued": requeued, "closed": 0}
