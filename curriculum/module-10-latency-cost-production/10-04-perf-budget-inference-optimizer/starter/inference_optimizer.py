from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WorkloadProfile:
    workload_id: str
    prompt_tokens: int
    output_tokens: int
    shared_prefix_ratio: float
    prefix_cache_hit_rate: float
    speculative_acceptance_rate: float


@dataclass(frozen=True)
class ServingProfile:
    profile_id: str
    quantization: str
    base_prefill_tok_per_ms: float
    base_decode_tpot_ms: float
    hourly_gpu_cost_usd: float
    max_sustained_tok_per_s: float
    quality_score: float
    supports_prefix_cache: bool = False
    supports_speculative: bool = False
    speculative_gamma: int = 4
    draft_overhead_ratio: float = 0.25


@dataclass(frozen=True)
class InferenceBudget:
    max_ttft_ms: float
    max_tpot_ms: float
    max_cost_per_1m_tokens_usd: float
    min_quality_score: float


@dataclass(frozen=True)
class OptimizationPlan:
    workload_id: str
    profile_id: str
    effective_prompt_tokens: float
    ttft_ms: float
    tpot_ms: float
    cost_per_1m_tokens_usd: float
    quality_score: float
    within_budget: bool


def evaluate_profile(
    workload: WorkloadProfile,
    profile: ServingProfile,
    budget: InferenceBudget,
) -> OptimizationPlan:
    """Naive baseline: ignores prefix cache reuse and speculative decoding speedup."""
    effective_prompt_tokens = float(workload.prompt_tokens)
    ttft_ms = round(effective_prompt_tokens / profile.base_prefill_tok_per_ms, 4)
    tpot_ms = round(profile.base_decode_tpot_ms, 4)
    cost_per_1m = round(
        ((profile.hourly_gpu_cost_usd / 3600.0) / profile.max_sustained_tok_per_s) * 1_000_000.0,
        4,
    )
    within_budget = (
        ttft_ms <= budget.max_ttft_ms
        and tpot_ms <= budget.max_tpot_ms
        and cost_per_1m <= budget.max_cost_per_1m_tokens_usd
        and profile.quality_score >= budget.min_quality_score
    )
    return OptimizationPlan(
        workload_id=workload.workload_id,
        profile_id=profile.profile_id,
        effective_prompt_tokens=round(effective_prompt_tokens, 4),
        ttft_ms=ttft_ms,
        tpot_ms=tpot_ms,
        cost_per_1m_tokens_usd=cost_per_1m,
        quality_score=profile.quality_score,
        within_budget=within_budget,
    )


def select_optimal_profile(
    workload: WorkloadProfile,
    profiles: list[ServingProfile],
    budget: InferenceBudget,
) -> OptimizationPlan:
    """Naive baseline: always returns the first profile without checking budgets."""
    if not profiles:
        raise ValueError("profiles cannot be empty")
    return evaluate_profile(workload, profiles[0], budget)
