import pytest
from lora_math import (
    compute_trainable_ratio,
    estimate_qlora_vram_gb,
    matmul,
    merge_lora_weights,
)


def test_matmul_and_shape_validation() -> None:
    assert matmul([[1.0, 2.0], [3.0, 4.0]], [[5.0, 6.0], [7.0, 8.0]]) == [
        [19.0, 22.0],
        [43.0, 50.0],
    ]
    with pytest.raises(ValueError):
        matmul([[1.0, 2.0]], [[1.0, 2.0]])
    with pytest.raises(ValueError):
        matmul([], [[1.0]])


def test_merge_lora_weights_does_not_mutate_base() -> None:
    base_w = [[1.0, 0.0], [0.0, 1.0]]
    lora_b = [[2.0], [4.0]]  # (2 x 1)
    lora_a = [[1.0, 3.0]]    # (1 x 2)
    merged = merge_lora_weights(base_w, lora_b, lora_a, alpha=0.5)
    # scale = 0.5 / 1 = 0.5; B @ A = [[2, 6], [4, 12]] -> scaled = [[1, 3], [2, 6]]
    assert merged == [[2.0, 3.0], [2.0, 7.0]]
    assert base_w == [[1.0, 0.0], [0.0, 1.0]]

    with pytest.raises(ValueError):
        merge_lora_weights(base_w, [[1.0]], lora_a, alpha=1.0)


def test_compute_trainable_ratio() -> None:
    res = compute_trainable_ratio(
        total_base_params=7_000_000_000,
        in_features=4096,
        out_features=4096,
        rank=16,
        num_adapted_matrices=64,
    )
    assert res["lora_params"] == 64 * 16 * 8192
    assert res["total_params"] == 7_000_000_000 + res["lora_params"]
    assert res["trainable_ratio"] == pytest.approx(0.001197, abs=1e-6)


def test_estimate_qlora_vram_gb_fit_and_overflow() -> None:
    # 7B 4-bit model on 24 GiB GPU should fit easily
    fit_7b = estimate_qlora_vram_gb(
        total_base_params=7_000_000_000,
        lora_params=8_388_608,
        quant_bits=4,
        activation_overhead_gb=1.5,
        gpu_vram_gb=24.0,
    )
    assert fit_7b["fits"] is True
    assert fit_7b["base_model_gb"] == pytest.approx(3.2596, abs=1e-3)
    assert fit_7b["total_vram_gb"] < 6.0
    assert fit_7b["headroom_gb"] > 18.0

    # 70B 4-bit model on 24 GiB GPU should NOT fit
    fit_70b = estimate_qlora_vram_gb(
        total_base_params=70_000_000_000,
        lora_params=40_000_000,
        quant_bits=4,
        activation_overhead_gb=2.0,
        gpu_vram_gb=24.0,
    )
    assert fit_70b["fits"] is False
    assert fit_70b["headroom_gb"] < 0
