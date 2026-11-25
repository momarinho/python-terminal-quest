def pair_node_latencies(nodes: list[str], latencies_ms: list[int]) -> list[str]:
    """Pair each node with its latency as '<node>:<latency>ms' (e.g. 'n1:12ms'); raise ValueError on length mismatch."""
    # TODO: use zip(..., strict=True) and a for loop
    return []


def first_degraded_stage(error_rates: list[float], threshold: float) -> int | None:
    """Return the 1-based index of the first stage strictly above threshold, else None."""
    # TODO: use enumerate(error_rates, start=1)
    return None


def simulate_backoff_attempts(
    initial_delay_ms: int,
    max_attempts: int,
    budget_ms: int,
) -> list[int]:
    """Return exponential backoff delays (doubling each attempt) whose cumulative sum fits within budget_ms."""
    # TODO: return [] if any input <= 0; loop while len(delays) < max_attempts and delay <= remaining
    return []
