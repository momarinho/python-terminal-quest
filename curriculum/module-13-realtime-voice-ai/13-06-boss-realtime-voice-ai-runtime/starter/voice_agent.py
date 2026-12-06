from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal

from audio_duplex import ConversationMessage, DuplexAudioController, DuplexConfig


@dataclass(frozen=True)
class CostRateCard:
    telephony_per_min: Decimal = Decimal("0.0130")
    asr_per_min: Decimal = Decimal("0.0043")
    llm_per_min: Decimal = Decimal("0.0185")
    tts_per_min: Decimal = Decimal("0.0150")


@dataclass(frozen=True)
class VoiceRuntimeConfig:
    max_ttfa_ms: int = 800
    filler_threshold_ms: int = 350
    filler_phrase: str = "One moment while I check that for you."
    pronunciation_dict: dict[str, str] = field(default_factory=dict)
    rate_card: CostRateCard = field(default_factory=CostRateCard)
    duplex: DuplexConfig = field(default_factory=DuplexConfig)


@dataclass(frozen=True)
class CallerEvent:
    """Simulated caller or telephony event.

    Supported event_type values:
      - "AMD_RESULT": payload {"machine": bool, "leave_voicemail": bool}
      - "DTMF_DIGIT": payload {"digit": str, "expected_length": int}
      - "USER_AUDIO": payload with vad_speech, transcript, eot_prob, speech_duration_ms,
        vad_confidence, played_ms, asr_final_ms, llm_ttft_ms, tts_ttfb_ms,
        tool_latency_ms, speculative_transcript
    """

    event_type: str
    timestamp_ms: int
    payload: dict[str, object]


@dataclass(frozen=True)
class AgentSessionSummary:
    session_id: str
    final_status: str
    language: str
    total_cost_usd: Decimal
    max_ttfa_ms_observed: int
    all_within_ttfa_budget: bool
    truncated_turns: int
    memory: list[ConversationMessage]
    actions: list[str]
    tts_chunks_emitted: list[str]
    verified_dtmf: str | None = None
    transfer_summary: str | None = None


@dataclass(frozen=True)
class BossEvalCase:
    case_id: str
    events: list[CallerEvent]
    duration_seconds: int
    expected_status: str
    expected_language: str
    max_ttfa_ms: int


class VoiceAgentRuntime:
    """End-to-end real-time voice AI agent runtime."""

    def __init__(self, config: VoiceRuntimeConfig | None = None) -> None:
        self.config = config or VoiceRuntimeConfig()
        self.duplex = DuplexAudioController(self.config.duplex)

    def run_session(
        self,
        session_id: str,
        events: list[CallerEvent],
        duration_seconds: int,
        llm_responder: Callable[[str, str, list[ConversationMessage]], list[str]],
    ) -> AgentSessionSummary:
        """Process a full call event stream and return an AgentSessionSummary."""
        raise NotImplementedError("Implement VoiceAgentRuntime.run_session")


def run_boss_eval_suite(
    cases: list[BossEvalCase],
    config: VoiceRuntimeConfig,
    llm_responder: Callable[[str, str, list[ConversationMessage]], list[str]],
) -> dict[str, object]:
    """Execute BossEvalCase scenarios and return total/passed/failed/pass_rate/results."""
    raise NotImplementedError("Implement run_boss_eval_suite")
