# Cascaded Routing & Confidence Escalation

Instead of guessing query difficulty up front, **cascaded routing** sends every eligible request to a fast, cheap **SLM** first, inspects the model's token confidence (`avg_logprob`), and escalates to an **LRM** only when confidence falls below a calibrated threshold—subject to strict **per-request** and **session** USD budgets.

## Contract & Data Models

In `cascade.py`, implement `CascadeRouter` using these provided types:

- **`ModelResponse`**: `text: str`, `avg_logprob: float`, `input_tokens: int`, `output_tokens: int`
- **`ModelClient` (`Protocol`)**: `invoke(self, model_id: str, prompt: str) -> ModelResponse`
- **`CascadeModelSpec`**: `model_id: str`, `cost_per_1k_input_usd: float`, `cost_per_1k_output_usd: float`, `estimated_call_cost_usd: float`
- **`CascadeResult`**:
  - `answer: str`, `final_model_id: str`
  - `escalated: bool`, `escalation_reason: str | None`
  - `slm_confidence: float`, `total_cost_usd: float`, `attempts: int`
- **`BudgetExhaustedError(Exception)`**: raised before invoking the SLM if `remaining_budget_usd <= 0` or `remaining_budget_usd < slm_spec.estimated_call_cost_usd`.

## Confidence & Cost Rules

1. **Confidence from `avg_logprob`:**
   $$\text{confidence} = \min(1.0, \max(0.0, e^{\text{avg\_logprob}}))$$
2. **Actual Call Cost:**
   $$\text{cost} = \text{round}\left(\frac{\text{input\_tokens}}{1000} \cdot c_{\text{in}} + \frac{\text{output\_tokens}}{1000} \cdot c_{\text{out}}, 6\right)$$
3. **Escalation Decision:**
   - Always invoke `slm_spec` first, deduct its actual cost from the session budget, and increment `total_requests`.
   - If `slm_confidence >= confidence_threshold`: return the SLM answer with `escalated=False`, `escalation_reason=None`, `attempts=1`.
   - If `slm_confidence < confidence_threshold`:
     - Check whether `slm_cost + lrm_spec.estimated_call_cost_usd <= max_request_budget_usd` AND `lrm_spec.estimated_call_cost_usd <= remaining_budget_usd`.
     - If **not** affordable, do **not** call the LRM; return the SLM answer with `escalated=False`, `escalation_reason="budget_capped"`, `attempts=1`.
     - If affordable, invoke `lrm_spec`, deduct its actual cost, increment `escalated_requests`, and return the LRM answer with `escalated=True`, `escalation_reason="low_confidence"`, `attempts=2`.
4. **Accounting Properties:** Expose `spent_usd`, `remaining_budget_usd`, `total_requests`, `escalated_requests`, and `escalation_rate` (`0.0` when `total_requests == 0`).
