from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Protocol


class BudgetExhaustedError(Exception):
    """Raised when the session budget cannot cover an initial SLM invocation."""


@dataclass(frozen=True)
class ModelResponse:
    text: str
    avg_logprob: float
    input_tokens: int
    output_tokens: int


class ModelClient(Protocol):
    def invoke(self, model_id: str, prompt: str) -> ModelResponse: ...


@dataclass(frozen=True)
class CascadeModelSpec:
    model_id: str
    cost_per_1k_input_usd: float
    cost_per_1k_output_usd: float
    estimated_call_cost_usd: float


@dataclass(frozen=True)
class CascadeResult:
    answer: str
    final_model_id: str
    escalated: bool
    escalation_reason: str | None
    slm_confidence: float
    total_cost_usd: float
    attempts: int


def logprob_to_confidence(avg_logprob: float) -> float:
    """Convert average token log-probability to a bounded [0.0, 1.0] confidence score."""
    return min(1.0, max(0.0, math.exp(avg_logprob)))


def compute_call_cost(spec: CascadeModelSpec, response: ModelResponse) -> float:
    """Compute actual USD cost for a model response rounded to 6 decimal places."""
    raw = (
        (response.input_tokens / 1000.0) * spec.cost_per_1k_input_usd
        + (response.output_tokens / 1000.0) * spec.cost_per_1k_output_usd
    )
    return round(raw, 6)


class CascadeRouter:
    """Cascaded SLM -> LRM router with logprob confidence escalation and budget ledger."""

    def __init__(
        self,
        client: ModelClient,
        slm_spec: CascadeModelSpec,
        lrm_spec: CascadeModelSpec,
        confidence_threshold: float = 0.75,
        max_request_budget_usd: float = 0.05,
        session_budget_usd: float = 1.0,
    ) -> None:
        self._client = client
        self.slm_spec = slm_spec
        self.lrm_spec = lrm_spec
        self.confidence_threshold = confidence_threshold
        self.max_request_budget_usd = max_request_budget_usd
        self.session_budget_usd = session_budget_usd
        self._spent_usd = 0.0
        self._total_requests = 0
        self._escalated_requests = 0

    @property
    def spent_usd(self) -> float:
        return round(self._spent_usd, 6)

    @property
    def remaining_budget_usd(self) -> float:
        return round(max(0.0, self.session_budget_usd - self._spent_usd), 6)

    @property
    def total_requests(self) -> int:
        return self._total_requests

    @property
    def escalated_requests(self) -> int:
        return self._escalated_requests

    @property
    def escalation_rate(self) -> float:
        if self._total_requests == 0:
            return 0.0
        return self._escalated_requests / self._total_requests

    def route(self, prompt: str) -> CascadeResult:
        """Execute SLM-first cascaded routing with confidence escalation and budget checks.

        Rules:
          1. If remaining_budget_usd <= 0.0 or remaining_budget_usd < slm_spec.estimated_call_cost_usd,
             raise BudgetExhaustedError before calling the client.
          2. Invoke slm_spec, record actual cost and total_requests, and compute slm_confidence.
          3. If slm_confidence >= confidence_threshold:
             return CascadeResult(..., escalated=False, escalation_reason=None, attempts=1).
          4. If slm_confidence < confidence_threshold:
             - If slm_cost + lrm_spec.estimated_call_cost_usd > max_request_budget_usd
               or lrm_spec.estimated_call_cost_usd > remaining_budget_usd:
               do not call LRM; return SLM result with escalated=False,
               escalation_reason="budget_capped", attempts=1.
             - Otherwise invoke lrm_spec, record actual cost and escalated_requests, and return
               LRM result with escalated=True, escalation_reason="low_confidence", attempts=2.
        """
        raise NotImplementedError("Implement CascadeRouter.route")
