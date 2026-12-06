# GPU VRAM & KV Cache Capacity Calculator

Before deploying a model on customer GPUs, an FDE must answer three capacity questions:
1. **Do the model weights fit in VRAM** at the chosen precision?
2. **How much KV cache does each active sequence consume** under Grouped-Query Attention (GQA)?
3. **How many concurrent sequences can the GPU(s) serve** without out-of-memory (OOM) crashes?

---

## 1. Memory Formulas

Use binary gigabytes (`BYTES_PER_GB = 1024 ** 3`) and megabytes (`1024 ** 2`):

* **Model Weights (GB):**
  $$\text{weights\_gb} = \frac{\text{num\_params\_billions} \times 10^9 \times \text{BYTES\_PER\_PARAM}[\text{precision}]}{1024^3}$$
  Supported `weight_precision` values (case-insensitive): `"fp16"` (2.0 B), `"bf16"` (2.0 B), `"int8"` (1.0 B), `"fp8"` (1.0 B), `"int4"` (0.5 B), `"int4-gguf"` (0.5 B).

* **Per-Token KV Cache (bytes):**
  $$\text{kv\_bytes\_per\_token} = 2 \times \text{num\_layers} \times \text{num\_kv\_heads} \times \text{head\_dim} \times \text{BYTES\_PER\_KV\_ELEM}[\text{kv\_precision}]$$
  The factor of `2` accounts for both Key and Value tensors. Supported `kv_precision` values: `"fp16"` (2.0 B), `"bf16"` (2.0 B), `"fp8"` (1.0 B), `"int8"` (1.0 B).

* **Usable VRAM & Concurrency:**
  - `usable_vram_gb = gpu_vram_gb * num_gpus * utilization_cap`
  - `remaining = usable_vram_gb - weights_gb - overhead_gb`
  - `fits_model = remaining >= 0.0`
  - `available_kv_gb = max(0.0, remaining)`
  - `max_concurrent_sequences = int(available_kv_gb // kv_per_sequence_gb)` when `fits_model` is `True`, else `0`.

* **Contiguous vs. PagedAttention Waste:**
  - `contiguous_waste_pct = ((max_seq_len - avg_seq_len) / max_seq_len) * 100.0`
  - `paged_blocks_per_sequence = math.ceil(avg_seq_len / block_size_tokens)`
  - `allocated_paged_tokens = paged_blocks_per_sequence * block_size_tokens`
  - `paged_waste_pct = ((allocated_paged_tokens - avg_seq_len) / allocated_paged_tokens) * 100.0`

---

## 2. Public Contract (`vram_calculator.py`)

Implement:
- `calculate_weights_gb(num_params_billions: float, precision: str) -> float`
- `calculate_kv_cache_per_token_bytes(model: ModelSpec, kv_precision: str = "fp16") -> int`
- `estimate_vram_capacity(model: ModelSpec, hardware: HardwareSpec, *, weight_precision: str = "fp16", kv_precision: str = "fp16", avg_seq_len: int = 2048, max_seq_len: int = 8192, block_size_tokens: int = 16) -> VramReport`

Raise `ValueError` on unknown precisions or invalid numeric bounds (non-positive dimensions/VRAM, `utilization_cap` outside `(0, 1]`, `overhead_gb < 0`, or `max_seq_len < avg_seq_len`).
