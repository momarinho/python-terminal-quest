import math

import pytest
from vram_calculator import (
    BYTES_PER_GB,
    HardwareSpec,
    ModelSpec,
    calculate_kv_cache_per_token_bytes,
    calculate_weights_gb,
    estimate_vram_capacity,
)

LLAMA_8B_GQA = ModelSpec(
    name="llama-3-8b",
    num_params_billions=8.0,
    num_layers=32,
    num_kv_heads=8,
    head_dim=128,
)

LLAMA_70B_GQA = ModelSpec(
    name="llama-3-70b",
    num_params_billions=70.0,
    num_layers=80,
    num_kv_heads=8,
    head_dim=128,
)


def test_calculate_weights_gb_across_precisions() -> None:
    assert calculate_weights_gb(8.0, "fp16") == round((8e9 * 2.0) / BYTES_PER_GB, 4)
    assert calculate_weights_gb(8.0, "INT8") == round((8e9 * 1.0) / BYTES_PER_GB, 4)
    assert calculate_weights_gb(70.0, "int4-gguf") == round((70e9 * 0.5) / BYTES_PER_GB, 4)


def test_kv_cache_per_token_gqa() -> None:
    # 2 * 32 * 8 * 128 * 2 bytes = 131,072 bytes (128 KiB/token)
    assert calculate_kv_cache_per_token_bytes(LLAMA_8B_GQA, "fp16") == 131072
    # FP8 halves KV cache per token
    assert calculate_kv_cache_per_token_bytes(LLAMA_8B_GQA, "fp8") == 65536


def test_estimate_vram_capacity_oom_vs_quantized_fit() -> None:
    single_48gb = HardwareSpec(gpu_vram_gb=48.0, num_gpus=1, utilization_cap=0.90, overhead_gb=2.0)

    oom_report = estimate_vram_capacity(
        LLAMA_70B_GQA,
        single_48gb,
        weight_precision="fp16",
    )
    assert oom_report.fits_model is False
    assert oom_report.available_kv_gb == 0.0
    assert oom_report.max_concurrent_sequences == 0

    gguf_report = estimate_vram_capacity(
        LLAMA_70B_GQA,
        single_48gb,
        weight_precision="int4-gguf",
        kv_precision="fp16",
        avg_seq_len=2048,
        max_seq_len=8192,
        block_size_tokens=16,
    )
    assert gguf_report.fits_model is True
    assert gguf_report.available_kv_gb > 0.0
    assert gguf_report.max_concurrent_sequences >= 10
    assert gguf_report.paged_blocks_per_sequence == math.ceil(2048 / 16)
    assert gguf_report.contiguous_waste_pct == 75.0
    assert gguf_report.paged_waste_pct == 0.0


def test_paged_attention_tail_waste_is_small() -> None:
    h100_80 = HardwareSpec(gpu_vram_gb=80.0, num_gpus=1, utilization_cap=0.90, overhead_gb=2.0)
    report = estimate_vram_capacity(
        LLAMA_8B_GQA,
        h100_80,
        weight_precision="bf16",
        avg_seq_len=500,
        max_seq_len=8192,
        block_size_tokens=16,
    )
    assert report.paged_blocks_per_sequence == 32
    assert report.contiguous_waste_pct > 90.0
    assert report.paged_waste_pct < 3.0


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        calculate_weights_gb(8.0, "fp4-unknown")
    with pytest.raises(ValueError):
        calculate_kv_cache_per_token_bytes(LLAMA_8B_GQA, "int4")
    with pytest.raises(ValueError):
        estimate_vram_capacity(
            LLAMA_8B_GQA,
            HardwareSpec(gpu_vram_gb=80.0, utilization_cap=1.2),
        )
    with pytest.raises(ValueError):
        estimate_vram_capacity(
            LLAMA_8B_GQA,
            HardwareSpec(gpu_vram_gb=80.0),
            avg_seq_len=4096,
            max_seq_len=2048,
        )
