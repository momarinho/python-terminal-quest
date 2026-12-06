# Policy-Driven LLM & VLM Router

In production AI gateways, **compliance and SLA constraints are hard gates**, while **tier selection and cost optimization are ranking rules** applied only to eligible models.

## Contract & Data Models

You will implement `PolicyRouter` in `router.py` using the provided dataclasses:

- **`ModelSpec`**:
  - `model_id: str`, `tier: Literal["slm", "frontier", "lrm", "vlm"]`
  - `supported_modalities: tuple[str, ...]` (e.g., `("text",)` or `("text", "image")`)
  - `allowed_regions: tuple[str, ...]` (e.g., `("eu-west", "us-east")`)
  - `allows_pii: bool`
  - `p95_latency_ms: float`
  - `cost_per_1k_input_usd: float`, `cost_per_1k_output_usd: float`
  - `quality_score: float` (0.0 to 1.0)
- **`RouteRequest`**:
  - `request_id: str`, `modality: Literal["text", "image"]`
  - `complexity: Literal["simple", "moderate", "reasoning"]`
  - `contains_pii: bool`, `required_region: str`
  - `max_latency_ms: float`, `max_cost_usd: float`
  - `estimated_input_tokens: int`, `estimated_output_tokens: int`
- **`RouteDecision`**:
  - `selected_model_id: str`, `tier: str`
  - `estimated_cost_usd: float`, `estimated_latency_ms: float`
  - `rejected_reasons: dict[str, list[str]]` (maps each rejected `model_id` to its list of failure codes)

## Cost Formula

$$\text{estimated\_cost\_usd} = \frac{\text{estimated\_input\_tokens}}{1000} \cdot \text{cost\_per\_1k\_input\_usd} + \frac{\text{estimated\_output\_tokens}}{1000} \cdot \text{cost\_per\_1k\_output\_usd}$$

Round `estimated_cost_usd` to 6 decimal places (`round(..., 6)`).

## Hard Policy Filters & Rejection Codes

Evaluate every `ModelSpec` in the catalog against all 5 hard constraints and record every violated reason code in `rejected_reasons[model.model_id]`:

1. `"unsupported_modality"`: `request.modality not in model.supported_modalities`
2. `"region_mismatch"`: `request.required_region not in model.allowed_regions`
3. `"pii_not_allowed"`: `request.contains_pii and not model.allows_pii`
4. `"latency_sla_exceeded"`: `model.p95_latency_ms > request.max_latency_ms`
5. `"budget_exceeded"`: `estimated_cost > request.max_cost_usd`

If **no** models pass all 5 hard filters, raise `PolicyViolationError` with a descriptive message.

## Complexity-Based Ranking (Eligible Models)

Among models that pass all hard filters:
- **`"simple"`**: Minimize `(estimated_cost_usd, p95_latency_ms, -quality_score, model_id)`.
- **`"moderate"`**: Prefer `"frontier"` or `"vlm"` tiers (`0` if `tier in ("frontier", "vlm")` else `1`), then `(estimated_cost_usd, p95_latency_ms, -quality_score, model_id)`.
- **`"reasoning"`**: Prefer `"lrm"` tier (`0` if `tier == "lrm"` else `1`), then `(-quality_score, estimated_cost_usd, p95_latency_ms, model_id)`.
