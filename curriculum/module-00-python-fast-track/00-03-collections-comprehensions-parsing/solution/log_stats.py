from __future__ import annotations

from collections import Counter, deque


def _parse_kv(line: str) -> dict[str, str]:
    return dict(part.split("=", 1) for part in line.split() if "=" in part)


def summarize_service_errors(lines: list[str], top_k: int = 2) -> dict[str, object]:
    """Parse structured log lines and return unique services, error counts, and top-k list."""
    if top_k < 1:
        raise ValueError("top_k must be >= 1")

    services: set[str] = set()
    errors: Counter[str] = Counter()

    for line in lines:
        fields = _parse_kv(line)
        level = fields.get("level")
        service = fields.get("service")
        if not level or not service:
            continue
        services.add(service)
        if level.upper() == "ERROR":
            errors[service] += 1

    return {
        "unique_services": sorted(services),
        "error_counts": dict(errors),
        "top_error_services": errors.most_common(top_k),
    }


class RollingLatencyWindow:
    """Bounded O(1) latency window backed by collections.deque."""

    def __init__(self, maxlen: int) -> None:
        if maxlen < 1:
            raise ValueError("maxlen must be >= 1")
        self._samples: deque[float] = deque(maxlen=maxlen)

    def record(self, ms: float) -> None:
        if ms < 0:
            raise ValueError("latency ms must be non-negative")
        self._samples.append(ms)

    def average(self) -> float:
        if not self._samples:
            return 0.0
        return sum(self._samples) / len(self._samples)

    def snapshot(self) -> list[float]:
        return list(self._samples)
