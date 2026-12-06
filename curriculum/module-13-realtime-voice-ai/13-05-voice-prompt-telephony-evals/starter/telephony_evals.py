from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class TelephonyAction:
    action: str
    target: str | None = None
    dtmf_buffer: str = ""
    summary: str = ""


@dataclass(frozen=True)
class CostRateCard:
    telephony_per_min: Decimal
    asr_per_min: Decimal
    llm_per_min: Decimal
    tts_per_min: Decimal


@dataclass(frozen=True)
class CallerScenario:
    scenario_id: str
    turns: list[str]
    expected_language: str
    expected_action: str
    max_latency_ms: int


@dataclass(frozen=True)
class EvalCaseResult:
    scenario_id: str
    passed: bool
    reason: str


@dataclass(frozen=True)
class EvalSuiteSummary:
    total: int
    passed: int
    failed: int
    pass_rate: float
    results: list[EvalCaseResult]


def apply_pronunciation_dict(text: str, dictionary: dict[str, str]) -> str:
    """Replace whole-word terms (case-insensitive) with their spoken pronunciations."""
    raise NotImplementedError("Implement apply_pronunciation_dict")


def format_digits_for_tts(digits: str) -> str:
    """Extract digits 0-9 and return space-separated English digit words."""
    raise NotImplementedError("Implement format_digits_for_tts")


def format_date_for_tts(iso_date: str) -> str:
    """Convert 'YYYY-MM-DD' into 'Month Day, Year' (e.g. '2026-03-05' -> 'March 5, 2026')."""
    raise NotImplementedError("Implement format_date_for_tts")


def build_asr_keyterms(domain_terms: list[str], boost: float = 2.0) -> list[dict[str, object]]:
    """Return deduplicated (case-insensitive, order-preserving) [{'term': ..., 'boost': boost}]."""
    raise NotImplementedError("Implement build_asr_keyterms")


class TelephonyController:
    """Handles language switching, AMD, DTMF collection, and warm human transfers."""

    def __init__(self, default_language: str = "en") -> None:
        self.current_language = default_language
        self._dtmf_buffer = ""

    def detect_language_switch(self, transcript: str) -> str:
        """Update and return current_language if explicit language cues appear."""
        raise NotImplementedError("Implement TelephonyController.detect_language_switch")

    def route_telephony_event(self, event_type: str, payload: dict[str, object]) -> TelephonyAction:
        """Route AMD_RESULT, DTMF_DIGIT, and WARM_TRANSFER events into TelephonyAction."""
        raise NotImplementedError("Implement TelephonyController.route_telephony_event")


def calculate_cost_per_minute_usd(rate_card: CostRateCard) -> Decimal:
    """Sum all 4 per-minute rates quantized to Decimal('0.0001') with ROUND_HALF_UP."""
    raise NotImplementedError("Implement calculate_cost_per_minute_usd")


def estimate_call_cost_usd(duration_seconds: int, rate_card: CostRateCard) -> Decimal:
    """Compute call cost for duration_seconds quantized to Decimal('0.0001') with ROUND_HALF_UP."""
    raise NotImplementedError("Implement estimate_call_cost_usd")


def run_caller_evals(
    scenarios: list[CallerScenario],
    simulator_fn: Callable[[CallerScenario], tuple[str, str, int]],
) -> EvalSuiteSummary:
    """Run simulated-caller scenarios and summarize pass/fail counts and pass_rate."""
    raise NotImplementedError("Implement run_caller_evals")
