import pytest
from production_planner import (
    ModelProfile,
    ProductionSla,
    ReplicaConfig,
    WorkloadRequest,
    evaluate_replica_config,
    recommend_fleet,
)

MODEL_70B = ModelProfile(
    name="llama-3-70b",
    num_params_billions=70.0,
    num_layers=80,
    num_kv_heads=8,
    head_dim=128,
)

REQUESTS = [
    WorkloadRequest("r1", arrival_ms=0.0, prompt_tokens=4000, output_tokens=80),
    WorkloadRequest("r2", arrival_ms=0.0, prompt_tokens=4000, output_tokens=120),
    WorkloadRequest("r3", arrival_ms=10.0, prompt_tokens=4000, output_tokens=60),
    WorkloadRequest("r4", arrival_ms=20.0, prompt_tokens=4000, output_tokens=100),
]

SLA = ProductionSla(
    max_p95_ttft_ms=500.0,
    max_avg_tpot_ms=25.0,
    max_cost_per_1m_tokens_usd=5.0,
    min_replica_throughput_tok_per_s=200.0,
    target_cluster_tok_per_s=600.0,
)


def test_vram_exceeded_returns_early_violation() -> None:
    oom_cfg = ReplicaConfig(
        config_id="fp16-1x80gb-oom",
        engine="vllm",
        gpu_vram_gb=80.0,
        gpus_per_replica=1,
        hourly_replica_cost_usd=3.5,
        weight_precision="fp16",
        kv_precision="fp16",
        prefill_tokens_per_ms=20.0,
        decode_step_ms=25.0,
        configured_max_batch_size=8,
    )
    report = evaluate_replica_config(MODEL_70B, oom_cfg, REQUESTS, SLA)
    assert report.fits_vram is False
    assert report.sla_passed is False
    assert report.violations == ("VRAM_EXCEEDED",)
    assert report.required_replicas == 0


def test_recommend_fleet_picks_lowest_cost_valid_config() -> None:
    slow_expensive = ReplicaConfig(
        config_id="fp16-2x80gb-no-opt",
        engine="vllm",
        gpu_vram_gb=80.0,
        gpus_per_replica=2,
        hourly_replica_cost_usd=7.0,
        weight_precision="fp16",
        kv_precision="fp16",
        prefill_tokens_per_ms=10.0,
        decode_step_ms=35.0,
        configured_max_batch_size=4,
    )
    sglang_opt = ReplicaConfig(
        config_id="int8-1x80gb-sglang",
        engine="sglang",
        gpu_vram_gb=80.0,
        gpus_per_replica=1,
        hourly_replica_cost_usd=3.2,
        weight_precision="int8",
        kv_precision="fp8",
        prefill_tokens_per_ms=25.0,
        decode_step_ms=24.0,
        configured_max_batch_size=4,
        supports_prefix_cache=True,
        shared_prefix_ratio=0.75,
        prefix_cache_hit_rate=0.80,
        supports_speculative=True,
        speculative_gamma=4,
        speculative_acceptance_rate=0.75,
        draft_overhead_ratio=0.25,
    )
    trt_fast_costly = ReplicaConfig(
        config_id="fp8-2x80gb-trt",
        engine="tensorrt-llm",
        gpu_vram_gb=80.0,
        gpus_per_replica=2,
        hourly_replica_cost_usd=7.5,
        weight_precision="fp8",
        kv_precision="fp8",
        prefill_tokens_per_ms=35.0,
        decode_step_ms=15.0,
        configured_max_batch_size=4,
        supports_prefix_cache=True,
        shared_prefix_ratio=0.75,
        prefix_cache_hit_rate=0.80,
    )

    slow_report = evaluate_replica_config(MODEL_70B, slow_expensive, REQUESTS, SLA)
    assert slow_report.sla_passed is False
    assert "TTFT_P95_EXCEEDED" in slow_report.violations
    assert "TPOT_EXCEEDED" in slow_report.violations

    best = recommend_fleet(MODEL_70B, [slow_expensive, trt_fast_costly, sglang_opt], REQUESTS, SLA)
    assert best.config_id == "int8-1x80gb-sglang"
    assert best.sla_passed is True
    assert best.violations == ()
    assert best.required_replicas >= 1
    assert best.total_hourly_cost_usd > 0.0


def test_no_valid_config_raises_value_error() -> None:
    strict_sla = ProductionSla(
        max_p95_ttft_ms=1.0,
        max_avg_tpot_ms=1.0,
        max_cost_per_1m_tokens_usd=0.01,
        min_replica_throughput_tok_per_s=10000.0,
        target_cluster_tok_per_s=20000.0,
    )
    cfg = ReplicaConfig(
        config_id="int8-1x80gb",
        engine="vllm",
        gpu_vram_gb=80.0,
        gpus_per_replica=1,
        hourly_replica_cost_usd=3.2,
        weight_precision="int8",
        kv_precision="fp8",
        prefill_tokens_per_ms=25.0,
        decode_step_ms=24.0,
        configured_max_batch_size=4,
    )
    with pytest.raises(ValueError):
        recommend_fleet(MODEL_70B, [cfg], REQUESTS, strict_sla)
