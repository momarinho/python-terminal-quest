import pytest
from inference_optimizer import (
    InferenceBudget,
    ServingProfile,
    WorkloadProfile,
    evaluate_profile,
    select_optimal_profile,
)

PROFILES = [
    ServingProfile(
        profile_id="fp16-baseline",
        quantization="fp16",
        base_prefill_tok_per_ms=10.0,
        base_decode_tpot_ms=35.0,
        hourly_gpu_cost_usd=12.0,
        max_sustained_tok_per_s=800.0,
        quality_score=0.98,
        supports_prefix_cache=False,
        supports_speculative=False,
    ),
    ServingProfile(
        profile_id="int4-aggressive-no-quality",
        quantization="int4",
        base_prefill_tok_per_ms=15.0,
        base_decode_tpot_ms=18.0,
        hourly_gpu_cost_usd=6.0,
        max_sustained_tok_per_s=2200.0,
        quality_score=0.82,
        supports_prefix_cache=True,
        supports_speculative=True,
    ),
    ServingProfile(
        profile_id="int8-prefix-spec",
        quantization="int8",
        base_prefill_tok_per_ms=12.0,
        base_decode_tpot_ms=28.0,
        hourly_gpu_cost_usd=8.0,
        max_sustained_tok_per_s=1800.0,
        quality_score=0.95,
        supports_prefix_cache=True,
        supports_speculative=True,
        speculative_gamma=4,
        draft_overhead_ratio=0.25,
    ),
]


def test_select_optimal_profile_hits_ttft_tpot_cost_and_quality_budgets() -> None:
    workload = WorkloadProfile(
        workload_id="rag-coding",
        prompt_tokens=6000,
        output_tokens=250,
        shared_prefix_ratio=0.75,
        prefix_cache_hit_rate=0.80,
        speculative_acceptance_rate=0.75,
    )
    budget = InferenceBudget(
        max_ttft_ms=250.0,
        max_tpot_ms=15.0,
        max_cost_per_1m_tokens_usd=1.50,
        min_quality_score=0.92,
    )

    plan = select_optimal_profile(workload, PROFILES, budget)
    assert plan.profile_id == "int8-prefix-spec"
    assert plan.within_budget is True
    assert plan.effective_prompt_tokens == 2400.0
    assert plan.ttft_ms == 200.0
    assert plan.tpot_ms < 15.0
    assert plan.cost_per_1m_tokens_usd <= 1.50


def test_prefix_cache_and_speculative_math() -> None:
    workload = WorkloadProfile(
        workload_id="chat",
        prompt_tokens=4000,
        output_tokens=100,
        shared_prefix_ratio=0.5,
        prefix_cache_hit_rate=1.0,
        speculative_acceptance_rate=0.5,
    )
    budget = InferenceBudget(
        max_ttft_ms=500.0,
        max_tpot_ms=30.0,
        max_cost_per_1m_tokens_usd=5.0,
        min_quality_score=0.9,
    )
    plan = evaluate_profile(workload, PROFILES[2], budget)
    # 4000 * (1 - 0.5*1.0) = 2000 tokens -> 2000 / 12.0 = 166.6667 ms
    assert plan.effective_prompt_tokens == 2000.0
    assert plan.ttft_ms == 166.6667
    # mean_accepted = 4 * 0.5 = 2.0 -> speedup = 3.0 / 1.25 = 2.4 -> 28.0 / 2.4 = 11.6667 ms
    assert plan.tpot_ms == 11.6667


def test_unachievable_budget_raises_value_error() -> None:
    workload = WorkloadProfile(
        workload_id="impossible",
        prompt_tokens=4000,
        output_tokens=100,
        shared_prefix_ratio=0.0,
        prefix_cache_hit_rate=0.0,
        speculative_acceptance_rate=0.0,
    )
    impossible_budget = InferenceBudget(
        max_ttft_ms=10.0,
        max_tpot_ms=5.0,
        max_cost_per_1m_tokens_usd=0.05,
        min_quality_score=0.99,
    )
    with pytest.raises(ValueError):
        select_optimal_profile(workload, PROFILES, impossible_budget)
