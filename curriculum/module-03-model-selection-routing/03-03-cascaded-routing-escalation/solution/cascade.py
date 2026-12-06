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
        """Execute SLM-first cascaded routing with confidence escalation and budget checks."""
        if (
            self.remaining_budget_usd <= 0.0
            or self.remaining_budget_usd < self.slm_spec.estimated_call_cost_usd
        ):
            raise BudgetExhaustedError(
                f"Remaining session budget ({self.remaining_budget_usd}) cannot cover SLM call."
            )

        slm_resp = self._client.invoke(self.slm_spec.model_id, prompt)
        slm_cost = compute_call_cost(self.slm_spec, slm_resp)
        slm_confidence = logprob_to_confidence(slm_resp.avg_logprob)

        self._spent_usd += slm_cost
        self._total_requests += 1

        if slm_confidence >= self.confidence_threshold:
            return CascadeResult(
                answer=slm_resp.text,
                final_model_id=self.slm_spec.model_id,
                escalated=False,
                escalation_reason=None,
                slm_confidence=slm_confidence,
                total_cost_usd=slm_cost,
                attempts=1,
            )

        can_afford_request = (
            slm_cost + self.lrm_spec.estimated_call_cost_usd <= self.max_request_budget_usd
        )
        can_afford_session = (
            self.lrm_spec.estimated_call_cost_usd <= self.remaining_budget_usd
        )
        if not (can_afford_request and can_afford_session):
            return CascadeResult(
                answer=slm_resp.text,
                final_model_id=self.slm_spec.model_id,
                escalated=False,
                escalation_reason="budget_capped",
                slm_confidence=slm_confidence,
                total_cost_usd=slm_cost,
                attempts=1,
            )

        lrm_resp = self._client.invoke(self.lrm_spec.model_id, prompt)
        lrm_cost = compute_call_cost(self.lrm_spec, lrm_resp)
        self._spent_usd += lrm_cost
        self._escalated_requests += 1

        return CascadeResult(
            answer=lrm_resp.text,
            final_model_id=self.lrm_spec.model_id,
            escalated=True,
            escalation_reason="low_confidence",
            slm_confidence=slm_confidence,
            total_cost_usd=round(slm_cost + lrm_cost, 6),
            attempts=2,
        )
