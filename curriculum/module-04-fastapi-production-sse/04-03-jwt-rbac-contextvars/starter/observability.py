from __future__ import annotations

from collections import Counter
from contextvars import ContextVar

from fastapi import FastAPI

REQUEST_ID_CTX: ContextVar[str | None] = ContextVar("request_id", default=None)


class MetricsRegistry:
    def __init__(self) -> None:
        self.requests_total = 0
        self.errors_total = 0
        self.by_path: Counter[str] = Counter()

    def record(self, path: str, status_code: int) -> None:
        self.requests_total += 1
        if status_code >= 400:
            self.errors_total += 1
        self.by_path[path] += 1

    def snapshot(self) -> dict[str, object]:
        return {
            "requests_total": self.requests_total,
            "errors_total": self.errors_total,
            "by_path": dict(self.by_path),
        }


def install_observability(
    app: FastAPI,
    log_sink: list[dict[str, object]],
    metrics: MetricsRegistry,
) -> None:
    """Attach HTTP middleware for X-Request-ID propagation, ContextVar reset, JSON logs, and metrics."""
    # TODO: install @app.middleware("http") propagating REQUEST_ID_CTX, setting X-Request-ID,
    # logging request metadata + recording metrics, and resetting ContextVar in finally.
    _ = app, log_sink, metrics
