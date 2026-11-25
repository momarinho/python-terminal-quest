def is_release_ready(checks: list[dict[str, object]]) -> bool:
    """Return True iff checks ([{'name', 'passed'}]) is non-empty and every check has passed=True."""
    # TODO: use bool(checks) and all(...)
    return False


def has_blocking_alert(alerts: list[dict[str, object]]) -> bool:
    """Return True if any alert ([{'severity', 'acked'}]) has severity == 'critical' and acked == False."""
    # TODO: use any(...)
    return False


def rank_endpoints(endpoints: list[dict[str, object]]) -> list[str]:
    """Return endpoint paths ([{'path', 'error_rate', 'p99_ms'}]) ordered by error_rate desc, p99_ms desc, path asc."""
    # TODO: use sorted(..., key=...) without mutating input
    return []


def fastest_healthy_region(regions: list[dict[str, object]]) -> str:
    """Return name of healthy region ([{'name', 'healthy', 'latency_ms'}]) with lowest latency_ms (tie-break name asc); raise ValueError if none."""
    # TODO: filter healthy regions, raise ValueError if none, use min(..., key=...)
    return ""
