# Boss: Production Inference Capacity Planner

In this capstone, you will build `production_planner.py`—an end-to-end inference capacity planner that sizes GPU VRAM, runs an iteration-level continuous batching simulation with prefix caching and speculative decoding, validates production SLAs, and recommends the lowest-cost replica fleet.

---

## 1. VRAM & Effective Batch Size

Using binary gigabytes (`BYTES_PER_GB = 1024 ** 3`):
- `weights_gb = (num_params_billions * 1e9 * BYTES_PER_PARAM[weight_precision.lower()]) / BYTES_PER_GB`
- `kv_per_token_bytes = 2 * num_layers * num_kv_heads * head_dim * BYTES_PER_KV_ELEM[kv_precision.lower()]`
- `avg_seq_len = max(1, round(sum(r.prompt_tokens + r.output_tokens for r in requests) / len(requests)))`
- `kv_per_sequence_gb = (kv_per_token_bytes * avg_seq_len) / BYTES_PER_GB`
- `usable_vram_gb = gpu_vram_gb * gpus_per_replica * utilization_cap`
- `remaining_kv_gb = usable_vram_gb - weights_gb - overhead_gb`
- `fits_vram = remaining_kv_gb >= 0.0`
- `vram_max_batch_size = int(remaining_kv_gb // kv_per_sequence_gb)` if `fits_vram` else `0`
- `effective_batch_size = min(configured_max_batch_size, vram_max_batch_size)`

If `not fits_vram` or `effective_batch_size < 1`, return `ReplicaPlanReport` immediately with `sla_passed=False` and `violations=("VRAM_EXCEEDED",)` (and zeroed latency/throughput/cost/replica fields).

---

## 2. Continuous Batching, Caching & Speculative Decoding

Sort requests by `(arrival_ms, request_id)`:
- **Prefix Caching:** When `supports_prefix_cache` is `True`, `eff_prompt = prompt_tokens * (1.0 - shared_prefix_ratio * prefix_cache_hit_rate)`.
- **Speculative Decoding:** When `supports_speculative` is `True` and `speculative_acceptance_rate > 0`, `speedup = max(1.0, (1.0 + speculative_gamma * speculative_acceptance_rate) / (1.0 + draft_overhead_ratio))` and `eff_decode_step_ms = decode_step_ms / speedup`.
- Run iteration-level continuous batching up to `effective_batch_size`.
- **Metrics:**
  - Nearest-rank p95 TTFT: sort `ttft_values` ascending, take index `min(len(ttft_values) - 1, math.ceil(0.95 * len(ttft_values)) - 1)`.
  - `throughput_tok_per_s = sum(r.output_tokens for r in sorted_reqs) / ((clock_ms - sorted_reqs[0].arrival_ms) / 1000.0)`
  - `cost_per_1m_tokens_usd = ((hourly_replica_cost_usd / 3600.0) / throughput_tok_per_s) * 1_000_000.0`
  - `required_replicas = math.ceil(sla.target_cluster_tok_per_s / throughput_tok_per_s)`
  - `total_hourly_cost_usd = required_replicas * hourly_replica_cost_usd`

---

## 3. SLA Violation Codes & Fleet Selection

Check violations in order:
1. `p95_ttft_ms > sla.max_p95_ttft_ms` -> `"TTFT_P95_EXCEEDED"`
2. `avg_tpot_ms > sla.max_avg_tpot_ms` -> `"TPOT_EXCEEDED"`
3. `cost_per_1m_tokens_usd > sla.max_cost_per_1m_tokens_usd` -> `"COST_BUDGET_EXCEEDED"`
4. `throughput_tok_per_s < sla.min_replica_throughput_tok_per_s` -> `"THROUGHPUT_BELOW_TARGET"`

`recommend_fleet(model, configs, requests, sla)` evaluates all configs, keeps those with `sla_passed=True` (raising `ValueError` if none pass), and returns the minimum by `(total_hourly_cost_usd, p95_ttft_ms, config_id)`.
