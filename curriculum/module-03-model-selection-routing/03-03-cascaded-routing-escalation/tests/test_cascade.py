import pytest
from cascade import (
    BudgetExhaustedError,
    CascadeModelSpec,
    CascadeRouter,
    ModelResponse,
)


class FakeModelClient:
    def __init__(self, responses: dict[tuple[str, str], ModelResponse]) -> None:
        self._responses = responses
        self.calls: list[tuple[str, str]] = []

    def invoke(self, model_id: str, prompt: str) -> ModelResponse:
        self.calls.append((model_id, prompt))
        return self._responses[(model_id, prompt)]


def _specs() -> tuple[CascadeModelSpec, CascadeModelSpec]:
    slm = CascadeModelSpec(
        model_id="slm-fast",
        cost_per_1k_input_usd=0.0002,
        cost_per_1k_output_usd=0.0004,
        estimated_call_cost_usd=0.001,
    )
    lrm = CascadeModelSpec(
        model_id="lrm-deep",
        cost_per_1k_input_usd=0.01,
        cost_per_1k_output_usd=0.03,
        estimated_call_cost_usd=0.04,
    )
    return slm, lrm


def test_confident_slm_skips_escalation() -> None:
    slm, lrm = _specs()
    client = FakeModelClient(
        {
            ("slm-fast", "classify ticket"): ModelResponse(
                text="billing",
                avg_logprob=-0.1,  # exp(-0.1) ~= 0.9048
                input_tokens=500,
                output_tokens=100,
            )
        }
    )
    router = CascadeRouter(client, slm, lrm, confidence_threshold=0.75)
    res = router.route("classify ticket")
    assert res.answer == "billing"
    assert res.final_model_id == "slm-fast"
    assert res.escalated is False
    assert res.escalation_reason is None
    assert res.attempts == 1
    assert res.total_cost_usd == 0.00014
    assert len(client.calls) == 1
    assert router.escalation_rate == 0.0


def test_low_confidence_slm_escalates_to_lrm() -> None:
    slm, lrm = _specs()
    client = FakeModelClient(
        {
            ("slm-fast", "prove invariant"): ModelResponse(
                text="unsure",
                avg_logprob=-0.8,  # exp(-0.8) ~= 0.4493
                input_tokens=500,
                output_tokens=100,
            ),
            ("lrm-deep", "prove invariant"): ModelResponse(
                text="verified proof",
                avg_logprob=-0.05,
                input_tokens=500,
                output_tokens=1000,
            ),
        }
    )
    router = CascadeRouter(
        client,
        slm,
        lrm,
        confidence_threshold=0.75,
        max_request_budget_usd=0.05,
        session_budget_usd=0.50,
    )
    res = router.route("prove invariant")
    assert res.answer == "verified proof"
    assert res.final_model_id == "lrm-deep"
    assert res.escalated is True
    assert res.escalation_reason == "low_confidence"
    assert res.attempts == 2
    assert res.total_cost_usd == 0.03514
    assert router.spent_usd == 0.03514
    assert router.escalation_rate == 1.0


def test_low_confidence_capped_by_request_budget_skips_lrm() -> None:
    slm, lrm = _specs()
    client = FakeModelClient(
        {
            ("slm-fast", "hard query"): ModelResponse(
                text="partial",
                avg_logprob=-0.9,
                input_tokens=500,
                output_tokens=100,
            )
        }
    )
    router = CascadeRouter(
        client,
        slm,
        lrm,
        confidence_threshold=0.75,
        max_request_budget_usd=0.01,
        session_budget_usd=1.0,
    )
    res = router.route("hard query")
    assert res.answer == "partial"
    assert res.final_model_id == "slm-fast"
    assert res.escalated is False
    assert res.escalation_reason == "budget_capped"
    assert res.attempts == 1
    assert len(client.calls) == 1


def test_exhausted_session_budget_raises() -> None:
    slm, lrm = _specs()
    client = FakeModelClient({})
    router = CascadeRouter(client, slm, lrm, session_budget_usd=0.0005)
    with pytest.raises(BudgetExhaustedError):
        router.route("anything")
