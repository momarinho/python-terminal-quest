import pytest
from enterprise_router import (
    EnterpriseModelSpec,
    EnterpriseRequest,
    EnterpriseRouter,
    ModelCallResponse,
    PolicyViolationError,
    TenantBudgetExceededError,
)


class FakeEnterpriseClient:
    def __init__(self, responses: dict[tuple[str, str], ModelCallResponse]) -> None:
        self._responses = responses
        self.calls: list[tuple[str, str]] = []

    def invoke(self, model_id: str, prompt: str) -> ModelCallResponse:
        self.calls.append((model_id, prompt))
        return self._responses[(model_id, prompt)]


def _catalog() -> list[EnterpriseModelSpec]:
    return [
        EnterpriseModelSpec(
            model_id="slm-eu-8b",
            tier="slm",
            supported_modalities=("text",),
            allowed_regions=("eu-west", "us-east"),
            allows_pii=True,
            p95_latency_ms=110.0,
            cost_per_1k_input_usd=0.0002,
            cost_per_1k_output_usd=0.0004,
            estimated_call_cost_usd=0.001,
            quality_score=0.74,
            total_params_b=8.0,
            active_params_b=8.0,
        ),
        EnterpriseModelSpec(
            model_id="frontier-moe-eu",
            tier="frontier",
            supported_modalities=("text",),
            allowed_regions=("eu-west", "us-east"),
            allows_pii=True,
            p95_latency_ms=420.0,
            cost_per_1k_input_usd=0.003,
            cost_per_1k_output_usd=0.009,
            estimated_call_cost_usd=0.012,
            quality_score=0.90,
            total_params_b=141.0,
            active_params_b=39.0,
        ),
        EnterpriseModelSpec(
            model_id="vlm-eu-doc",
            tier="vlm",
            supported_modalities=("text", "image"),
            allowed_regions=("eu-west",),
            allows_pii=True,
            p95_latency_ms=500.0,
            cost_per_1k_input_usd=0.004,
            cost_per_1k_output_usd=0.010,
            estimated_call_cost_usd=0.015,
            quality_score=0.88,
            total_params_b=32.0,
            active_params_b=32.0,
        ),
        EnterpriseModelSpec(
            model_id="lrm-us-deep",
            tier="lrm",
            supported_modalities=("text",),
            allowed_regions=("us-east",),
            allows_pii=False,
            p95_latency_ms=2000.0,
            cost_per_1k_input_usd=0.015,
            cost_per_1k_output_usd=0.050,
            estimated_call_cost_usd=0.045,
            quality_score=0.97,
            total_params_b=70.0,
            active_params_b=70.0,
        ),
    ]


def test_slm_low_confidence_escalates_to_compliant_eu_frontier() -> None:
    client = FakeEnterpriseClient(
        {
            ("slm-eu-8b", "ambiguous clause"): ModelCallResponse(
                text="unsure",
                avg_logprob=-0.8,
                input_tokens=500,
                output_tokens=100,
                latency_ms=95.0,
            ),
            ("frontier-moe-eu", "ambiguous clause"): ModelCallResponse(
                text="compliant interpretation",
                avg_logprob=-0.05,
                input_tokens=500,
                output_tokens=400,
                latency_ms=390.0,
            ),
        }
    )
    router = EnterpriseRouter(
        catalog=_catalog(),
        client=client,
        tenant_budgets_usd={"acme-eu": 1.0},
        confidence_threshold=0.75,
    )
    req = EnterpriseRequest(
        request_id="r1",
        tenant_id="acme-eu",
        prompt="ambiguous clause",
        modality="text",
        complexity="simple",
        contains_pii=True,
        required_region="eu-west",
        max_latency_ms=1000.0,
        max_request_cost_usd=0.05,
        estimated_input_tokens=500,
        estimated_output_tokens=400,
    )
    res = router.route(req)
    assert res.initial_model_id == "slm-eu-8b"
    assert res.final_model_id == "frontier-moe-eu"
    assert res.final_tier == "frontier"
    assert res.escalated is True
    assert res.escalation_reason == "low_confidence"
    assert "pii_not_allowed" in res.rejected_reasons["lrm-us-deep"]
    assert "region_mismatch" in res.rejected_reasons["lrm-us-deep"]

    metrics = router.get_tenant_metrics("acme-eu")
    assert metrics.total_requests == 1
    assert metrics.escalations == 1
    assert metrics.requests_by_tier == {"frontier": 1}


def test_image_pii_eu_routes_to_vlm() -> None:
    client = FakeEnterpriseClient(
        {
            ("vlm-eu-doc", "scan invoice"): ModelCallResponse(
                text="total=420.00",
                avg_logprob=-0.05,
                input_tokens=1200,
                output_tokens=100,
                latency_ms=460.0,
            )
        }
    )
    router = EnterpriseRouter(_catalog(), client, {"acme-eu": 1.0})
    req = EnterpriseRequest(
        request_id="r2",
        tenant_id="acme-eu",
        prompt="scan invoice",
        modality="image",
        complexity="moderate",
        contains_pii=True,
        required_region="eu-west",
        max_latency_ms=800.0,
        max_request_cost_usd=0.05,
        estimated_input_tokens=1200,
        estimated_output_tokens=100,
    )
    res = router.route(req)
    assert res.final_model_id == "vlm-eu-doc"
    assert res.final_tier == "vlm"
    assert res.escalated is False


def test_policy_violation_and_tenant_budget_errors() -> None:
    client = FakeEnterpriseClient({})
    router = EnterpriseRouter(_catalog(), client, {"broke-tenant": 0.0005})

    bad_policy_req = EnterpriseRequest(
        request_id="r3",
        tenant_id="broke-tenant",
        prompt="x",
        modality="image",
        complexity="simple",
        contains_pii=True,
        required_region="ap-south",
        max_latency_ms=100.0,
        max_request_cost_usd=0.0001,
        estimated_input_tokens=100,
        estimated_output_tokens=50,
    )
    with pytest.raises(PolicyViolationError):
        router.route(bad_policy_req)

    budget_req = EnterpriseRequest(
        request_id="r4",
        tenant_id="broke-tenant",
        prompt="x",
        modality="text",
        complexity="simple",
        contains_pii=True,
        required_region="eu-west",
        max_latency_ms=500.0,
        max_request_cost_usd=0.05,
        estimated_input_tokens=100,
        estimated_output_tokens=50,
    )
    with pytest.raises(TenantBudgetExceededError):
        router.route(budget_req)
