from __future__ import annotations

from typing import Any


def matmul(a: list[list[float]], b: list[list[float]]) -> list[list[float]]:
    """Multiply 2D matrices a (m x k) and b (k x n) in pure Python.

    Raises ValueError on empty, ragged, or incompatible matrices.
    """
    raise NotImplementedError("Implement matmul")


def merge_lora_weights(
    base_w: list[list[float]],
    lora_b: list[list[float]],
    lora_a: list[list[float]],
    alpha: float,
) -> list[list[float]]:
    """Compute W' = W + (alpha / r) * (B @ A) without mutating base_w.

    base_w: (out_features x in_features)
    lora_b: (out_features x r)
    lora_a: (r x in_features)
    Raises ValueError on invalid or mismatched shapes or r <= 0.
    """
    raise NotImplementedError("Implement merge_lora_weights")


def compute_trainable_ratio(
    total_base_params: int,
    in_features: int,
    out_features: int,
    rank: int,
    num_adapted_matrices: int,
) -> dict[str, Any]:
    """Return lora_params, total_params, and trainable_ratio (rounded to 6 decimals)."""
    raise NotImplementedError("Implement compute_trainable_ratio")


def estimate_qlora_vram_gb(
    total_base_params: int,
    lora_params: int,
    quant_bits: int = 4,
    optimizer_bytes_per_trainable_param: int = 8,
    activation_overhead_gb: float = 1.5,
    gpu_vram_gb: float = 24.0,
) -> dict[str, Any]:
    """Estimate QLoRA VRAM in GiB (1024**3 bytes) and check if it fits on gpu_vram_gb.

    Returns keys:
      base_model_gb, trainable_overhead_gb, activation_overhead_gb,
      total_vram_gb, fits, headroom_gb
    """
    raise NotImplementedError("Implement estimate_qlora_vram_gb")
