from __future__ import annotations

from typing import Any

GIB = 1024**3


def _validate_matrix(matrix: list[list[float]], name: str) -> tuple[int, int]:
    if not matrix or not matrix[0]:
        raise ValueError(f"{name} must be a non-empty 2D matrix")
    cols = len(matrix[0])
    if any(len(row) != cols for row in matrix):
        raise ValueError(f"{name} must be rectangular")
    return len(matrix), cols


def matmul(a: list[list[float]], b: list[list[float]]) -> list[list[float]]:
    """Multiply 2D matrices a (m x k) and b (k x n) in pure Python."""
    rows_a, cols_a = _validate_matrix(a, "a")
    rows_b, cols_b = _validate_matrix(b, "b")
    if cols_a != rows_b:
        raise ValueError(f"Incompatible shapes for matmul: ({rows_a}, {cols_a}) vs ({rows_b}, {cols_b})")
    return [
        [sum(float(a[i][k]) * float(b[k][j]) for k in range(cols_a)) for j in range(cols_b)]
        for i in range(rows_a)
    ]


def merge_lora_weights(
    base_w: list[list[float]],
    lora_b: list[list[float]],
    lora_a: list[list[float]],
    alpha: float,
) -> list[list[float]]:
    """Compute W' = W + (alpha / r) * (B @ A) without mutating base_w."""
    out_features, in_features = _validate_matrix(base_w, "base_w")
    b_rows, b_cols = _validate_matrix(lora_b, "lora_b")
    a_rows, a_cols = _validate_matrix(lora_a, "lora_a")

    if b_rows != out_features or a_cols != in_features or b_cols != a_rows or a_rows <= 0:
        raise ValueError("LoRA adapter dimensions do not align with base_w")

    scale = float(alpha) / a_rows
    delta = matmul(lora_b, lora_a)
    return [
        [float(base_w[i][j]) + scale * delta[i][j] for j in range(in_features)]
        for i in range(out_features)
    ]


def compute_trainable_ratio(
    total_base_params: int,
    in_features: int,
    out_features: int,
    rank: int,
    num_adapted_matrices: int,
) -> dict[str, Any]:
    """Return lora_params, total_params, and trainable_ratio (rounded to 6 decimals)."""
    if (
        total_base_params <= 0
        or in_features <= 0
        or out_features <= 0
        or rank <= 0
        or num_adapted_matrices < 0
    ):
        raise ValueError("Invalid parameter dimensions for LoRA ratio")

    lora_params = num_adapted_matrices * rank * (in_features + out_features)
    total_params = total_base_params + lora_params
    trainable_ratio = round(lora_params / total_params, 6)
    return {
        "lora_params": lora_params,
        "total_params": total_params,
        "trainable_ratio": trainable_ratio,
    }


def estimate_qlora_vram_gb(
    total_base_params: int,
    lora_params: int,
    quant_bits: int = 4,
    optimizer_bytes_per_trainable_param: int = 8,
    activation_overhead_gb: float = 1.5,
    gpu_vram_gb: float = 24.0,
) -> dict[str, Any]:
    """Estimate QLoRA VRAM in GiB (1024**3 bytes) and check if it fits on gpu_vram_gb."""
    if (
        total_base_params <= 0
        or lora_params < 0
        or quant_bits <= 0
        or optimizer_bytes_per_trainable_param < 0
        or activation_overhead_gb < 0
        or gpu_vram_gb <= 0
    ):
        raise ValueError("Invalid QLoRA VRAM estimation arguments")

    base_bytes = total_base_params * (quant_bits / 8.0)
    trainable_bytes = lora_params * (2 + 2 + optimizer_bytes_per_trainable_param)
    base_model_gb = round(base_bytes / GIB, 4)
    trainable_overhead_gb = round(trainable_bytes / GIB, 4)
    total_vram_gb = round((base_bytes + trainable_bytes) / GIB + activation_overhead_gb, 4)
    fits = total_vram_gb <= gpu_vram_gb
    headroom_gb = round(gpu_vram_gb - total_vram_gb, 4)
    return {
        "base_model_gb": base_model_gb,
        "trainable_overhead_gb": trainable_overhead_gb,
        "activation_overhead_gb": float(activation_overhead_gb),
        "total_vram_gb": total_vram_gb,
        "fits": fits,
        "headroom_gb": headroom_gb,
    }
