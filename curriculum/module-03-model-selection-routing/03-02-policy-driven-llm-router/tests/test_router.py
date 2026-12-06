import pytest
from router import ModelSpec, PolicyRouter, PolicyViolationError, RouteRequest


def _sample_catalog() -> list[ModelSpec]:
    return [
        ModelSpec(
            model_id="slm-eu-8b",
            tier="slm",
            supported_modalities=("text",),
            allowed_regions=("eu-west", "us-east"),
            allows_pii=True,
            p95_latency_ms=120.0,
            cost_per_1k_input_usd=0.0002,
            cost_per_1k_output_usd=0.0004,
            quality_score=0.74,
        ),
        ModelSpec(
            model_id="frontier-us-4o",
            tier="frontier",
            supported_modalities=("text", "image"),
            allowed_regions=("us-east",),
            allows_pii=False,
            p95_latency_ms=650.0,
            cost_per_1k_input_usd=0.005,
            cost_per_1k_output_usd=0.015,
            quality_score=0.91,
        ),
        ModelSpec(
            model_id="vlm-eu-vision",
            tier="vlm",
            supported_modalities=("text", "image"),
            allowed_regions=("eu-west",),
            allows_pii=True,
            p95_latency_ms=520.0,
            cost_per_1k_input_usd=0.003,
            cost_per_1k_output_usd=0.009,
            quality_score=0.87,
        ),
        ModelSpec(
            model_id="lrm-us-reasoner",
            tier="lrm",
            supported_modalities=("text",),
            allowed_regions=("us-east",),
            allows_pii=False,
            p95_latency_ms=2200.0,
            cost_per_1k_input_usd=0.015,
            cost_per_1k_output_usd=0.060,
            quality_score=0.97,
        ),
    ]


def test_simple_pii_eu_routes_to_slm_and_records_rejections() -> None:
    router = PolicyRouter(_sample_catalog())
    req = RouteRequest(
        request_id="req-1",
        modality="text",
        complexity="simple",
        contains_pii=True,
        required_region="eu-west",
        max_latency_ms=1000.0,
        max_cost_usd=0.05,
        estimated_input_tokens=500,
        estimated_output_tokens=200,
    )
    decision = router.route(req)
    assert decision.selected_model_id == "slm-eu-8b"
    assert decision.tier == "slm"
    assert decision.estimated_cost_usd == 0.00018
    assert "pii_not_allowed" in decision.rejected_reasons["frontier-us-4o"]
    assert "region_mismatch" in decision.rejected_reasons["frontier-us-4o"]
    assert "latency_sla_exceeded" in decision.rejected_reasons["lrm-us-reasoner"]


def test_image_modality_selects_compliant_vlm() -> None:
    router = PolicyRouter(_sample_catalog())
    req = RouteRequest(
        request_id="req-2",
        modality="image",
        complexity="moderate",
        contains_pii=True,
        required_region="eu-west",
        max_latency_ms=800.0,
        max_cost_usd=0.05,
        estimated_input_tokens=1500,
        estimated_output_tokens=300,
    )
    decision = router.route(req)
    assert decision.selected_model_id == "vlm-eu-vision"
    assert decision.tier == "vlm"
    assert "unsupported_modality" in decision.rejected_reasons["slm-eu-8b"]
    assert "unsupported_modality" in decision.rejected_reasons["lrm-us-reasoner"]


def test_reasoning_complexity_prefers_lrm_when_compliant() -> None:
    router = PolicyRouter(_sample_catalog())
    req = RouteRequest(
        request_id="req-3",
        modality="text",
        complexity="reasoning",
        contains_pii=False,
        required_region="us-east",
        max_latency_ms=3000.0,
        max_cost_usd=0.20,
        estimated_input_tokens=1000,
        estimated_output_tokens=1000,
    )
    decision = router.route(req)
    assert decision.selected_model_id == "lrm-us-reasoner"
    assert decision.tier == "lrm"


def test_policy_violation_raised_when_no_model_complies() -> None:
    router = PolicyRouter(_sample_catalog())
    req = RouteRequest(
        request_id="req-4",
        modality="image",
        complexity="reasoning",
        contains_pii=True,
        required_region="ap-south",
        max_latency_ms=200.0,
        max_cost_usd=0.0001,
        estimated_input_tokens=1000,
        estimated_output_tokens=500,
    )
    with pytest.raises(PolicyViolationError):
        router.route(req)
