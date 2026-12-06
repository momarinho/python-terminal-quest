from __future__ import annotations

from dataclasses import dataclass

BYTES_PER_GB = 1024**3

BYTES_PER_PARAM: dict[str, float] = {
    "fp16": 2.0,
    "bf16": 2.0,
    "int8": 1.0,
    "fp8": 1.0,
    "int4": 0.5,
    "int4-gguf": 0.5,
}

BYTES_PER_KV_ELEM: dict[str, float] = {
    "fp16": 2.0,
    "bf16": 2.0,
    "fp8": 1.0,
    "int8": 1.0,
}


@dataclass(frozen=True)
class ModelProfile:
    name: str
    num_params_billions: float
    num_layers: int
    num_kv_heads: int
    head_dim: int


@dataclass(frozen=True)
class ReplicaConfig:
    config_id: str
    engine: str
    gpu_vram_gb: float
    gpus_per_replica: int
    hourly_replica_cost_usd: float
    weight_precision: str
    kv_precision: str
    prefill_tokens_per_ms: float
    decode_step_ms: float
    configured_max_batch_size: int
    utilization_cap: float = 0.90
    overhead_gb: float = 2.0
    supports_prefix_cache: bool = False
    prefix_cache_hit_rate: float = 0.0
    shared_prefix_ratio: float = 0.0
    supports_speculative: bool = False
    speculative_gamma: int = 4
    speculative_acceptance_rate: float = 0.0
    draft_overhead_ratio: float = 0.25


@dataclass(frozen=True)
class WorkloadRequest:
    request_id: str
    arrival_ms: float
    prompt_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class ProductionSla:
    max_p95_ttft_ms: float
    max_avg_tpot_ms: float
    max_cost_per_1m_tokens_usd: float
    min_replica_throughput_tok_per_s: float
    target_cluster_tok_per_s: float


@dataclass(frozen=True)
class ReplicaPlanReport:
    config_id: str
    engine: str
    fits_vram: bool
    weights_gb: float
    kv_per_sequence_gb: float
    vram_max_batch_size: int
    effective_batch_size: int
    p95_ttft_ms: float
    avg_tpot_ms: float
    throughput_tok_per_s: float
    cost_per_1m_tokens_usd: float
    required_replicas: int
    total_hourly_cost_usd: float
    sla_passed: bool
    violations: tuple[str, ...]


def evaluate_replica_config(
    model: ModelProfile,
    config: ReplicaConfig,
    requests: list[WorkloadRequest],
    sla: ProductionSla,
) -> ReplicaPlanReport:
    """Evaluate VRAM fit, continuous batching SLAs, and fleet replica count.

    Expected violation codes:
    - 'VRAM_EXCEEDED' (early return when weights + overhead exceed usable VRAM or effective_batch_size < 1)
    - 'TTFT_P95_EXCEEDED'
    - 'TPOT_EXCEEDED'
    - 'COST_BUDGET_EXCEEDED'
    - 'THROUGHPUT_BELOW_TARGET'
    Raises ValueError if requests is empty or precisions/bounds are invalid.
    """
    raise NotImplementedError("Implement evaluate_replica_config")


def recommend_fleet(
    model: ModelProfile,
    configs: list[ReplicaConfig],
    requests: list[WorkloadRequest],
    sla: ProductionSla,
) -> ReplicaPlanReport:
    """Select the lowest-total-hourly-cost ReplicaPlanReport that passes all SLAs.

    Raises ValueError if configs is empty or no configuration satisfies all constraints.
    """
    raise NotImplementedError("Implement recommend_fleet")
