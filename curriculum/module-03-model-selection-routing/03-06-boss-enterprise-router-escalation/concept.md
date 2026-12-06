# Boss: Multi-Constraint Enterprise Model Router & Escalation Engine

This boss stage combines every concept from Module 3 into a single production-grade `EnterpriseRouter` in `enterprise_router.py`:
- **Hard policy filtering** across modality (`"text"` / `"image"`), region residency, PII compliance, p95 latency SLA, and per-request USD cap.
- **Complexity-aware ranking** across `"slm"`, `"frontier"`, `"lrm"`, and `"vlm"` tiers (with MoE `total_params_b` / `active_params_b` catalog metadata).
- **Confidence-based escalation** when an initial `"slm"` response has `logprob_to_confidence(avg_logprob) < confidence_threshold`.
- **Per-tenant budget ledger & telemetry** (`TenantMetrics`).

## Contract & Rejection Codes

1. **Hard Policy Filter** (recorded in `rejected_reasons[model_id]`):
   - `"unsupported_modality"`: `request.modality not in model.supported_modalities`
   - `"region_mismatch"`: `request.required_region not in model.allowed_regions`
   - `"pii_not_allowed"`: `request.contains_pii and not model.allows_pii`
   - `"latency_sla_exceeded"`: `model.p95_latency_ms > request.max_latency_ms`
   - `"budget_exceeded"`: `estimated_cost > request.max_request_cost_usd`
   - Raise `PolicyViolationError` if no model passes all 5 checks.
2. **Initial Model Ranking:**
   - `"simple"`: `(estimated_cost, p95_latency_ms, -quality_score, model_id)`
   - `"moderate"`: `(0 if tier in ("frontier", "vlm") else 1, estimated_cost, p95_latency_ms, -quality_score, model_id)`
   - `"reasoning"`: `(0 if tier == "lrm" else 1, -quality_score, estimated_cost, p95_latency_ms, model_id)`
3. **Tenant Budget Gate:** Before invoking the initial model, if `tenant_remaining_usd <= 0.0` or `tenant_remaining_usd < initial_model.estimated_call_cost_usd`, raise `TenantBudgetExceededError`.
4. **Cascaded Escalation (SLM only):**
   - If `initial_model.tier == "slm"` and `logprob_to_confidence(resp.avg_logprob) < confidence_threshold`:
     - Pick the best compliant `"lrm"` or `"frontier"` candidate (preferring `"lrm"`, then `-quality_score`, `estimated_call_cost_usd`, `model_id`).
     - If none exist in the compliant pool, return the SLM result with `escalated=False`, `escalation_reason="no_compliant_escalation_target"`.
     - If `initial_cost + target.estimated_call_cost_usd > request.max_request_cost_usd` or `target.estimated_call_cost_usd > tenant_remaining_usd`, return the SLM result with `escalated=False`, `escalation_reason="budget_capped"`.
     - Otherwise invoke `target`, charge actual cost to the tenant, and return `escalated=True`, `escalation_reason="low_confidence"`.
5. **Telemetry:** `get_tenant_metrics(tenant_id)` returns `TenantMetrics(total_requests, escalations, total_cost_usd, p95_latency_ms, requests_by_tier)`.
