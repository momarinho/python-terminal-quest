from __future__ import annotations

from collections import Counter, deque


def summarize_service_errors(lines: list[str], top_k: int = 2) -> dict[str, object]:
    """Parse structured log lines and return unique services, error counts, and top-k list."""
    _ = (Counter, lines, top_k)
    raise NotImplementedError("Implement summarize_service_errors")


class RollingLatencyWindow:
    """Bounded O(1) latency window backed by collections.deque."""

    def __init__(self, maxlen: int) -> None:
        _ = (deque, maxlen)
        raise NotImplementedError("Implement RollingLatencyWindow")

    def record(self, ms: float) -> None:
        raise NotImplementedError

    def average(self) -> float:
        raise NotImplementedError

    def snapshot(self) -> list[float]:
        raise NotImplementedError
