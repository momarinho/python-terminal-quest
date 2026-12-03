from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EvalCaseResult:
    case_id: str
    passed: bool
    latency_ms: float
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class EvalSummary:
    total_cases: int
    passed_cases: int
    pass_rate: float
    p50_latency_ms: float
    p95_latency_ms: float
    total_cost_usd: float


def summarize_eval_run(
    results: list[EvalCaseResult],
    price_per_1k_input: float = 0.0005,
    price_per_1k_output: float = 0.0015,
) -> EvalSummary:
    """Aggregate pass_rate (round(..., 4)), p50/p95 latencies, and total_cost_usd (round(..., 6)).

    Raise ValueError if `results` is empty.
    """
    raise NotImplementedError("TODO: summarize_eval_run")


def compute_retrieval_metrics(
    rankings: list[tuple[str, list[str]]],
    k: int = 3,
) -> dict[str, float]:
    """Compute {'recall_at_k': round(..., 4), 'mrr_at_k': round(..., 4)} over rankings.

    Raise ValueError if `rankings` is empty or `k < 1`.
    """
    raise NotImplementedError("TODO: compute_retrieval_metrics")
