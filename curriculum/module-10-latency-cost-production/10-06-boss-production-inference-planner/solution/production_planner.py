from __future__ import annotations

import math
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


@dataclass
class _ActiveSlot:
    request: WorkloadRequest
    remaining_tokens: int
    first_token_ms: float


def _validate_inputs(
    model: ModelProfile,
    config: ReplicaConfig,
    requests: list[WorkloadRequest],
) -> None:
    if not requests:
        raise ValueError("requests cannot be empty")
    if model.num_params_billions <= 0 or model.num_layers <= 0 or model.num_kv_heads <= 0 or model.head_dim <= 0:
        raise ValueError("Model dimensions must be positive")
    if config.weight_precision.lower() not in BYTES_PER_PARAM:
        raise ValueError(f"Unsupported weight precision: {config.weight_precision}")
    if config.kv_precision.lower() not in BYTES_PER_KV_ELEM:
        raise ValueError(f"Unsupported KV precision: {config.kv_precision}")
    if config.gpu_vram_gb <= 0 or config.gpus_per_replica < 1 or not (0.0 < config.utilization_cap <= 1.0):
        raise ValueError("Invalid hardware replica bounds")
    if config.prefill_tokens_per_ms <= 0 or config.decode_step_ms <= 0 or config.configured_max_batch_size < 1:
        raise ValueError("Invalid engine speed or batch size")
    for req in requests:
        if req.arrival_ms < 0 or req.prompt_tokens < 1 or req.output_tokens < 1:
            raise ValueError(f"Invalid request bounds: {req.request_id}")


def evaluate_replica_config(
    model: ModelProfile,
    config: ReplicaConfig,
    requests: list[WorkloadRequest],
    sla: ProductionSla,
) -> ReplicaPlanReport:
    """Evaluate VRAM fit, continuous batching SLAs, and fleet replica count."""
    _validate_inputs(model, config, requests)

    weight_bytes = model.num_params_billions * 1_000_000_000 * BYTES_PER_PARAM[config.weight_precision.lower()]
    weights_gb = round(weight_bytes / BYTES_PER_GB, 4)

    kv_per_token_bytes = (
        2 * model.num_layers * model.num_kv_heads * model.head_dim * BYTES_PER_KV_ELEM[config.kv_precision.lower()]
    )
    avg_seq_len = max(1, round(sum(r.prompt_tokens + r.output_tokens for r in requests) / len(requests)))
    kv_per_seq_gb = round((kv_per_token_bytes * avg_seq_len) / BYTES_PER_GB, 6)

    usable_vram_gb = config.gpu_vram_gb * config.gpus_per_replica * config.utilization_cap
    remaining_kv_gb = usable_vram_gb - weights_gb - config.overhead_gb
    fits_vram = remaining_kv_gb >= 0.0
    vram_max_batch = int(remaining_kv_gb // kv_per_seq_gb) if fits_vram and kv_per_seq_gb > 0 else 0
    effective_batch_size = min(config.configured_max_batch_size, vram_max_batch)

    if not fits_vram or effective_batch_size < 1:
        return ReplicaPlanReport(
            config_id=config.config_id,
            engine=config.engine,
            fits_vram=fits_vram,
            weights_gb=weights_gb,
            kv_per_sequence_gb=kv_per_seq_gb,
            vram_max_batch_size=vram_max_batch,
            effective_batch_size=effective_batch_size,
            p95_ttft_ms=0.0,
            avg_tpot_ms=0.0,
            throughput_tok_per_s=0.0,
            cost_per_1m_tokens_usd=0.0,
            required_replicas=0,
            total_hourly_cost_usd=0.0,
            sla_passed=False,
            violations=("VRAM_EXCEEDED",),
        )

    sorted_reqs = sorted(requests, key=lambda r: (r.arrival_ms, r.request_id))
    cache_factor = (
        1.0 - config.shared_prefix_ratio * config.prefix_cache_hit_rate
        if config.supports_prefix_cache
        else 1.0
    )

    if config.supports_speculative and config.speculative_acceptance_rate > 0:
        mean_acc = config.speculative_gamma * config.speculative_acceptance_rate
        speedup = max(1.0, (1.0 + mean_acc) / (1.0 + config.draft_overhead_ratio))
        eff_decode_step_ms = config.decode_step_ms / speedup
    else:
        eff_decode_step_ms = config.decode_step_ms

    clock_ms = sorted_reqs[0].arrival_ms
    next_idx = 0
    active: list[_ActiveSlot] = []
    ttft_values: list[float] = []
    tpot_values: list[float] = []

    while next_idx < len(sorted_reqs) or active:
        if not active and next_idx < len(sorted_reqs) and sorted_reqs[next_idx].arrival_ms > clock_ms:
            clock_ms = sorted_reqs[next_idx].arrival_ms

        while (
            len(active) < effective_batch_size
            and next_idx < len(sorted_reqs)
            and sorted_reqs[next_idx].arrival_ms <= clock_ms
        ):
            req = sorted_reqs[next_idx]
            next_idx += 1
            eff_prompt = req.prompt_tokens * cache_factor
            clock_ms += eff_prompt / config.prefill_tokens_per_ms
            active.append(_ActiveSlot(request=req, remaining_tokens=req.output_tokens, first_token_ms=clock_ms))

        clock_ms += eff_decode_step_ms
        still_active: list[_ActiveSlot] = []
        for slot in active:
            slot.remaining_tokens -= 1
            if slot.remaining_tokens == 0:
                req = slot.request
                ttft_values.append(slot.first_token_ms - req.arrival_ms)
                tpot_values.append((clock_ms - slot.first_token_ms) / req.output_tokens)
            else:
                still_active.append(slot)
        active = still_active

    ttft_sorted = sorted(ttft_values)
    p95_idx = min(len(ttft_sorted) - 1, math.ceil(0.95 * len(ttft_sorted)) - 1)
    p95_ttft_ms = round(ttft_sorted[p95_idx], 4)
    avg_tpot_ms = round(sum(tpot_values) / len(tpot_values), 4)

    total_time_ms = clock_ms - sorted_reqs[0].arrival_ms
    total_output_tokens = sum(r.output_tokens for r in sorted_reqs)
    throughput_tok_per_s = round(total_output_tokens / (total_time_ms / 1000.0), 4)
    cost_per_1m = round(
        ((config.hourly_replica_cost_usd / 3600.0) / throughput_tok_per_s) * 1_000_000.0,
        4,
    )
    required_replicas = math.ceil(sla.target_cluster_tok_per_s / throughput_tok_per_s)
    total_hourly_cost_usd = round(required_replicas * config.hourly_replica_cost_usd, 4)

    violations: list[str] = []
    if p95_ttft_ms > sla.max_p95_ttft_ms:
        violations.append("TTFT_P95_EXCEEDED")
    if avg_tpot_ms > sla.max_avg_tpot_ms:
        violations.append("TPOT_EXCEEDED")
    if cost_per_1m > sla.max_cost_per_1m_tokens_usd:
        violations.append("COST_BUDGET_EXCEEDED")
    if throughput_tok_per_s < sla.min_replica_throughput_tok_per_s:
        violations.append("THROUGHPUT_BELOW_TARGET")

    return ReplicaPlanReport(
        config_id=config.config_id,
        engine=config.engine,
        fits_vram=fits_vram,
        weights_gb=weights_gb,
        kv_per_sequence_gb=kv_per_seq_gb,
        vram_max_batch_size=vram_max_batch,
        effective_batch_size=effective_batch_size,
        p95_ttft_ms=p95_ttft_ms,
        avg_tpot_ms=avg_tpot_ms,
        throughput_tok_per_s=throughput_tok_per_s,
        cost_per_1m_tokens_usd=cost_per_1m,
        required_replicas=required_replicas,
        total_hourly_cost_usd=total_hourly_cost_usd,
        sla_passed=len(violations) == 0,
        violations=tuple(violations),
    )


def recommend_fleet(
    model: ModelProfile,
    configs: list[ReplicaConfig],
    requests: list[WorkloadRequest],
    sla: ProductionSla,
) -> ReplicaPlanReport:
    """Select the lowest-total-hourly-cost ReplicaPlanReport that passes all SLAs."""
    if not configs:
        raise ValueError("configs cannot be empty")
    reports = [evaluate_replica_config(model, cfg, requests, sla) for cfg in configs]
    valid = [report for report in reports if report.sla_passed]
    if not valid:
        raise ValueError("No replica configuration satisfies all VRAM and SLA constraints")
    return min(valid, key=lambda r: (r.total_hourly_cost_usd, r.p95_ttft_ms, r.config_id))
