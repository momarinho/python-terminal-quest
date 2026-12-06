from __future__ import annotations

import math
from dataclasses import dataclass

BYTES_PER_GB = 1024**3
BYTES_PER_MB = 1024**2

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
class ModelSpec:
    name: str
    num_params_billions: float
    num_layers: int
    num_kv_heads: int
    head_dim: int


@dataclass(frozen=True)
class HardwareSpec:
    gpu_vram_gb: float
    num_gpus: int = 1
    utilization_cap: float = 0.90
    overhead_gb: float = 2.0


@dataclass(frozen=True)
class VramReport:
    weights_gb: float
    kv_per_token_mb: float
    kv_per_sequence_gb: float
    usable_vram_gb: float
    available_kv_gb: float
    fits_model: bool
    max_concurrent_sequences: int
    paged_blocks_per_sequence: int
    contiguous_waste_pct: float
    paged_waste_pct: float


def calculate_weights_gb(num_params_billions: float, precision: str) -> float:
    """Return model weight memory in binary GB (1024**3 bytes), rounded to 4 decimals."""
    if num_params_billions <= 0:
        raise ValueError("num_params_billions must be positive")
    key = precision.lower()
    if key not in BYTES_PER_PARAM:
        raise ValueError(f"Unsupported weight precision: {precision}")
    total_bytes = num_params_billions * 1_000_000_000 * BYTES_PER_PARAM[key]
    return round(total_bytes / BYTES_PER_GB, 4)


def calculate_kv_cache_per_token_bytes(model: ModelSpec, kv_precision: str = "fp16") -> int:
    """Return KV-cache bytes per token across all layers for K and V tensors."""
    if model.num_layers <= 0 or model.num_kv_heads <= 0 or model.head_dim <= 0:
        raise ValueError("Model layer, KV head, and head_dim counts must be positive")
    key = kv_precision.lower()
    if key not in BYTES_PER_KV_ELEM:
        raise ValueError(f"Unsupported KV precision: {kv_precision}")
    return int(2 * model.num_layers * model.num_kv_heads * model.head_dim * BYTES_PER_KV_ELEM[key])


def estimate_vram_capacity(
    model: ModelSpec,
    hardware: HardwareSpec,
    *,
    weight_precision: str = "fp16",
    kv_precision: str = "fp16",
    avg_seq_len: int = 2048,
    max_seq_len: int = 8192,
    block_size_tokens: int = 16,
) -> VramReport:
    """Estimate VRAM fit, max concurrent sequences, and contiguous vs PagedAttention waste."""
    if hardware.gpu_vram_gb <= 0 or hardware.num_gpus < 1:
        raise ValueError("Hardware GPU VRAM and num_gpus must be positive")
    if not (0.0 < hardware.utilization_cap <= 1.0):
        raise ValueError("utilization_cap must be in (0, 1]")
    if hardware.overhead_gb < 0:
        raise ValueError("overhead_gb cannot be negative")
    if avg_seq_len < 1 or max_seq_len < avg_seq_len or block_size_tokens < 1:
        raise ValueError("Invalid sequence length or block_size_tokens")

    weights_gb = calculate_weights_gb(model.num_params_billions, weight_precision)
    kv_per_token_bytes = calculate_kv_cache_per_token_bytes(model, kv_precision)
    kv_per_token_mb = round(kv_per_token_bytes / BYTES_PER_MB, 6)
    kv_per_sequence_gb = round((kv_per_token_bytes * avg_seq_len) / BYTES_PER_GB, 6)

    usable_vram_gb = round(hardware.gpu_vram_gb * hardware.num_gpus * hardware.utilization_cap, 4)
    remaining = usable_vram_gb - weights_gb - hardware.overhead_gb
    fits_model = remaining >= 0.0
    available_kv_gb = round(max(0.0, remaining), 4)
    max_concurrent = (
        int(available_kv_gb // kv_per_sequence_gb) if fits_model and kv_per_sequence_gb > 0 else 0
    )

    paged_blocks = math.ceil(avg_seq_len / block_size_tokens)
    allocated_paged_tokens = paged_blocks * block_size_tokens
    contiguous_waste_pct = round(((max_seq_len - avg_seq_len) / max_seq_len) * 100.0, 2)
    paged_waste_pct = round(
        ((allocated_paged_tokens - avg_seq_len) / allocated_paged_tokens) * 100.0,
        2,
    )

    return VramReport(
        weights_gb=weights_gb,
        kv_per_token_mb=kv_per_token_mb,
        kv_per_sequence_gb=kv_per_sequence_gb,
        usable_vram_gb=usable_vram_gb,
        available_kv_gb=available_kv_gb,
        fits_model=fits_model,
        max_concurrent_sequences=max_concurrent,
        paged_blocks_per_sequence=paged_blocks,
        contiguous_waste_pct=contiguous_waste_pct,
        paged_waste_pct=paged_waste_pct,
    )
