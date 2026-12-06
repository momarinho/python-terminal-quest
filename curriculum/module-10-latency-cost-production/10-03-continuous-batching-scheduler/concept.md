# Continuous Batching vs. Static Batching Scheduler

In production LLM serving, request output lengths vary wildly—a classification call might emit 10 tokens while a code-generation call emits 500 tokens. **Static batching** suffers from severe head-of-line blocking because every request in a batch is held until the longest sequence finishes. **Continuous (iteration-level) batching** schedules at every decode step, immediately evicting completed sequences and admitting waiting requests.

---

## 1. Simulation Rules

Sort requests deterministically by `(arrival_ms, request_id)` and validate:
- `requests` must be non-empty.
- `prefill_tokens_per_ms > 0`, `decode_step_ms > 0`, `max_batch_size >= 1`.
- Each request has `arrival_ms >= 0`, `prompt_tokens >= 1`, `output_tokens >= 1`.
- Raise `ValueError` on any violation.

### Static Batching (`simulate_static_batching`)
1. Partition sorted requests into chunks of `max_batch_size`.
2. For each chunk:
   - `batch_start = max(clock_ms, max(r.arrival_ms for r in chunk))`
   - `prefill_ms = sum(r.prompt_tokens for r in chunk) / prefill_tokens_per_ms`
   - `first_token_ms = batch_start + prefill_ms`
   - `max_out = max(r.output_tokens for r in chunk)`
   - `batch_end = first_token_ms + max_out * decode_step_ms`
   - Each request in the chunk records `padded_slot_steps += max_out - r.output_tokens`, `ttft_ms = first_token_ms - r.arrival_ms`, `e2e_ms = batch_end - r.arrival_ms`, and `tpot_ms = (batch_end - first_token_ms) / r.output_tokens`.
   - Advance `clock_ms = batch_end`.

### Continuous Batching (`simulate_continuous_batching`)
1. Initialize `clock_ms = sorted_reqs[0].arrival_ms`, `padded_slot_steps = 0`, and an empty `active` list.
2. Loop while pending requests remain or `active` is non-empty:
   - If `active` is empty and the next pending request arrives in the future, advance `clock_ms` to its `arrival_ms`.
   - While `len(active) < max_batch_size` and the next pending request has `arrival_ms <= clock_ms`:
     - Admit it, advance `clock_ms += req.prompt_tokens / prefill_tokens_per_ms`, and record `first_token_ms = clock_ms`.
   - Execute one decode step (`clock_ms += decode_step_ms`), decrement `remaining` by 1 for all active requests, and immediately evict any request with `remaining == 0` (recording its `ttft_ms`, `e2e_ms`, `tpot_ms`, and `finish_ms = clock_ms`).

### Aggregate Metrics & Comparison
- `total_time_ms = clock_ms - sorted_reqs[0].arrival_ms`
- `throughput_tok_per_s = sum(r.output_tokens for r in sorted_reqs) / (total_time_ms / 1000.0)`
- `compare_schedulers(requests, config)` returns `SchedulerComparison` with `throughput_speedup = continuous.throughput_tok_per_s / static.throughput_tok_per_s`, `avg_ttft_reduction_ms = static.avg_ttft_ms - continuous.avg_ttft_ms`, `avg_tpot_reduction_ms = static.avg_tpot_ms - continuous.avg_tpot_ms`, and `padded_waste_eliminated = static.padded_slot_steps - continuous.padded_slot_steps`.
