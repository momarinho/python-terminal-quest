# Perf Budget: Optimizing TTFT, TPOT & Cost per 1M Tokens

Your enterprise RAG and coding assistant currently runs on an unoptimized FP16 baseline without prefix caching or speculative decoding—missing both its `max_ttft_ms` and `max_cost_per_1m_tokens_usd` budgets.

Your goal is to replace the naive baseline selector with a cost- and SLA-aware optimizer that models three production levers:

1. **Prefix / KV Cache Reuse:**
   When `profile.supports_prefix_cache` is `True`:
   $$\text{effective\_prompt\_tokens} = \text{prompt\_tokens} \times (1 - \text{shared\_prefix\_ratio} \times \text{prefix\_cache\_hit\_rate})$$
   Otherwise `effective_prompt_tokens = float(workload.prompt_tokens)`.
   $$\text{ttft\_ms} = \frac{\text{effective\_prompt\_tokens}}{\text{base\_prefill\_tok\_per\_ms}}$$

2. **Speculative Decoding:**
   When `profile.supports_speculative` is `True` and `workload.speculative_acceptance_rate > 0`:
   $$\text{mean\_accepted} = \text{speculative\_gamma} \times \text{speculative\_acceptance\_rate}$$
   $$\text{speedup} = \max\left(1.0,\ \frac{1.0 + \text{mean\_accepted}}{1.0 + \text{draft\_overhead\_ratio}}\right)$$
   $$\text{tpot\_ms} = \frac{\text{base\_decode\_tpot\_ms}}{\text{speedup}}$$
   Otherwise `tpot_ms = profile.base_decode_tpot_ms`.

3. **Cost per 1M Tokens (USD):**
   $$\text{cost\_per\_1m\_tokens\_usd} = \frac{\text{hourly\_gpu\_cost\_usd} / 3600.0}{\text{max\_sustained\_tok\_per\_s}} \times 1{,}000{,}000$$

---

## Public Contract (`inference_optimizer.py`)

Implement:
- `evaluate_profile(workload: WorkloadProfile, profile: ServingProfile, budget: InferenceBudget) -> OptimizationPlan` (rounding numeric outputs to 4 decimal places).
- `select_optimal_profile(workload: WorkloadProfile, profiles: list[ServingProfile], budget: InferenceBudget) -> OptimizationPlan`:
  - Evaluates all profiles and filters those with `within_budget == True` (meeting `ttft_ms <= max_ttft_ms`, `tpot_ms <= max_tpot_ms`, `cost_per_1m_tokens_usd <= max_cost_per_1m_tokens_usd`, and `quality_score >= min_quality_score`).
  - Raises `ValueError` if `profiles` is empty or no profile satisfies all budget constraints.
  - Selects the valid plan with the lowest `(cost_per_1m_tokens_usd, ttft_ms + tpot_ms, profile_id)`.
