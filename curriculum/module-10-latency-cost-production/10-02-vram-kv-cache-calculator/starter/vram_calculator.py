from __future__ import annotations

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
    """Return model weight memory in binary GB (1024**3 bytes), rounded to 4 decimals.

    Raises ValueError if num_params_billions <= 0 or precision is not in BYTES_PER_PARAM.
    """
    raise NotImplementedError("Implement calculate_weights_gb")


def calculate_kv_cache_per_token_bytes(model: ModelSpec, kv_precision: str = "fp16") -> int:
    """Return KV-cache bytes per token across all layers for K and V tensors.

    Formula: 2 * num_layers * num_kv_heads * head_dim * BYTES_PER_KV_ELEM[kv_precision].
    Raises ValueError on non-positive model dimensions or unknown kv_precision.
    """
    raise NotImplementedError("Implement calculate_kv_cache_per_token_bytes")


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
    """Estimate VRAM fit, max concurrent sequences, and contiguous vs PagedAttention waste.

    Raises ValueError for invalid hardware bounds, avg_seq_len < 1,
    max_seq_len < avg_seq_len, or block_size_tokens < 1.
    """
    raise NotImplementedError("Implement estimate_vram_capacity")
