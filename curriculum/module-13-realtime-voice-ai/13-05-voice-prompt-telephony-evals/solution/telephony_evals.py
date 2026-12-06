from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

_DIGIT_WORDS = {
    "0": "zero",
    "1": "one",
    "2": "two",
    "3": "three",
    "4": "four",
    "5": "five",
    "6": "six",
    "7": "seven",
    "8": "eight",
    "9": "nine",
}

_QUANT = Decimal("0.0001")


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
    result = text
    for term, spoken in dictionary.items():
        if not term:
            continue
        result = re.sub(rf"\b{re.escape(term)}\b", spoken, result, flags=re.IGNORECASE)
    return result


def format_digits_for_tts(digits: str) -> str:
    """Extract digits 0-9 and return space-separated English digit words."""
    return " ".join(_DIGIT_WORDS[ch] for ch in digits if ch in _DIGIT_WORDS)


def format_date_for_tts(iso_date: str) -> str:
    """Convert 'YYYY-MM-DD' into 'Month Day, Year' (e.g. '2026-03-05' -> 'March 5, 2026')."""
    parsed = date.fromisoformat(iso_date.strip())
    return f"{parsed.strftime('%B')} {parsed.day}, {parsed.year}"


def build_asr_keyterms(domain_terms: list[str], boost: float = 2.0) -> list[dict[str, object]]:
    """Return deduplicated (case-insensitive, order-preserving) [{'term': ..., 'boost': boost}]."""
    seen: set[str] = set()
    keyterms: list[dict[str, object]] = []
    for raw in domain_terms:
        cleaned = raw.strip()
        if not cleaned:
            continue
        lowered = cleaned.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        keyterms.append({"term": cleaned, "boost": boost})
    return keyterms


class TelephonyController:
    """Handles language switching, AMD, DTMF collection, and warm human transfers."""

    def __init__(self, default_language: str = "en") -> None:
        self.current_language = default_language
        self._dtmf_buffer = ""

    def detect_language_switch(self, transcript: str) -> str:
        """Update and return current_language if explicit language cues appear."""
        lowered = transcript.lower()
        if "español" in lowered or "spanish" in lowered:
            self.current_language = "es"
        elif "português" in lowered or "portuguese" in lowered:
            self.current_language = "pt"
        elif "english" in lowered or "inglés" in lowered:
            self.current_language = "en"
        return self.current_language

    def route_telephony_event(self, event_type: str, payload: dict[str, object]) -> TelephonyAction:
        """Route AMD_RESULT, DTMF_DIGIT, and WARM_TRANSFER events into TelephonyAction."""
        if event_type == "AMD_RESULT":
            if bool(payload.get("machine")):
                if bool(payload.get("leave_voicemail")):
                    return TelephonyAction(action="LEAVE_VOICEMAIL", summary="awaiting_beep")
                return TelephonyAction(action="HANGUP_VOICEMAIL", summary="amd_machine_hangup")
            return TelephonyAction(action="CONTINUE_HUMAN", summary="amd_human_verified")

        if event_type == "DTMF_DIGIT":
            digit = str(payload.get("digit", ""))
            expected_length = int(payload.get("expected_length", 4))
            if digit == "#":
                submitted = self._dtmf_buffer
                self._dtmf_buffer = ""
                return TelephonyAction(
                    action="DTMF_COMPLETE",
                    dtmf_buffer=submitted,
                    summary="dtmf_collected",
                )
            self._dtmf_buffer += digit
            if len(self._dtmf_buffer) >= expected_length:
                submitted = self._dtmf_buffer
                self._dtmf_buffer = ""
                return TelephonyAction(
                    action="DTMF_COMPLETE",
                    dtmf_buffer=submitted,
                    summary="dtmf_collected",
                )
            return TelephonyAction(
                action="DTMF_COLLECTING",
                dtmf_buffer=self._dtmf_buffer,
                summary="dtmf_pending",
            )

        if event_type == "WARM_TRANSFER":
            caller_name = str(payload.get("caller_name", "Caller"))
            intent = str(payload.get("intent", "support"))
            verified = bool(payload.get("verified", False))
            queue = str(payload.get("queue", "tier2"))
            return TelephonyAction(
                action="WARM_TRANSFER",
                target=queue,
                summary=f"caller={caller_name}; intent={intent}; verified={verified}",
            )

        raise ValueError(f"Unsupported telephony event_type: {event_type}")


def calculate_cost_per_minute_usd(rate_card: CostRateCard) -> Decimal:
    """Sum all 4 per-minute rates quantized to Decimal('0.0001') with ROUND_HALF_UP."""
    total = (
        rate_card.telephony_per_min
        + rate_card.asr_per_min
        + rate_card.llm_per_min
        + rate_card.tts_per_min
    )
    return total.quantize(_QUANT, rounding=ROUND_HALF_UP)


def estimate_call_cost_usd(duration_seconds: int, rate_card: CostRateCard) -> Decimal:
    """Compute call cost for duration_seconds quantized to Decimal('0.0001') with ROUND_HALF_UP."""
    per_min = calculate_cost_per_minute_usd(rate_card)
    cost = (Decimal(duration_seconds) / Decimal(60)) * per_min
    return cost.quantize(_QUANT, rounding=ROUND_HALF_UP)


def run_caller_evals(
    scenarios: list[CallerScenario],
    simulator_fn: Callable[[CallerScenario], tuple[str, str, int]],
) -> EvalSuiteSummary:
    """Run simulated-caller scenarios and summarize pass/fail counts and pass_rate."""
    results: list[EvalCaseResult] = []
    passed_count = 0

    for scenario in scenarios:
        actual_lang, actual_action, latency_ms = simulator_fn(scenario)
        failures: list[str] = []
        if actual_lang != scenario.expected_language:
            failures.append(f"lang={actual_lang}!={scenario.expected_language}")
        if actual_action != scenario.expected_action:
            failures.append(f"action={actual_action}!={scenario.expected_action}")
        if latency_ms > scenario.max_latency_ms:
            failures.append(f"latency={latency_ms}>{scenario.max_latency_ms}")

        ok = not failures
        if ok:
            passed_count += 1
        results.append(
            EvalCaseResult(
                scenario_id=scenario.scenario_id,
                passed=ok,
                reason="ok" if ok else "; ".join(failures),
            )
        )

    total = len(scenarios)
    failed_count = total - passed_count
    pass_rate = (passed_count / total) if total > 0 else 0.0
    return EvalSuiteSummary(
        total=total,
        passed=passed_count,
        failed=failed_count,
        pass_rate=pass_rate,
        results=results,
    )
