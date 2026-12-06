from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from audio_duplex import (
    ConversationMessage,
    DuplexAudioController,
    DuplexConfig,
    WordTiming,
)

_QUANT = Decimal("0.0001")
_BOUNDARIES = (".", "!", "?", ";")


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
    """Simulated caller or telephony event."""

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


def _apply_pronunciation(text: str, dictionary: dict[str, str]) -> str:
    result = text
    for term, spoken in dictionary.items():
        if term:
            result = re.sub(rf"\b{re.escape(term)}\b", spoken, result, flags=re.IGNORECASE)
    return result


def _chunk_tokens(tokens: list[str], min_chunk_chars: int = 12) -> list[str]:
    chunks: list[str] = []
    buf = ""
    for tok in tokens:
        buf += tok
        stripped = buf.strip()
        if buf.rstrip().endswith(_BOUNDARIES) and len(stripped) >= min_chunk_chars:
            chunks.append(stripped)
            buf = ""
    tail = buf.strip()
    if tail:
        chunks.append(tail)
    return chunks


def _detect_language(transcript: str, current_lang: str) -> str:
    lowered = transcript.lower()
    if "español" in lowered or "spanish" in lowered:
        return "es"
    if "português" in lowered or "portuguese" in lowered:
        return "pt"
    if "english" in lowered or "inglés" in lowered:
        return "en"
    return current_lang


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
        self.duplex = DuplexAudioController(self.config.duplex)
        memory: list[ConversationMessage] = []
        actions: list[str] = []
        tts_chunks_emitted: list[str] = []
        ttfa_history: list[int] = []
        dtmf_buf = ""
        verified_dtmf: str | None = None
        transfer_summary: str | None = None
        language = "en"
        final_status = "COMPLETED"

        for event in events:
            if event.event_type == "AMD_RESULT":
                if bool(event.payload.get("machine")):
                    if bool(event.payload.get("leave_voicemail")):
                        actions.append("LEAVE_VOICEMAIL")
                        final_status = "VOICEMAIL_LEFT"
                    else:
                        actions.append("HANGUP_VOICEMAIL")
                        final_status = "ENDED_VOICEMAIL"
                    break
                actions.append("CONTINUE_HUMAN")
                continue

            if event.event_type == "DTMF_DIGIT":
                digit = str(event.payload.get("digit", ""))
                expected_len = int(event.payload.get("expected_length", 4))
                if digit == "#":
                    verified_dtmf = dtmf_buf
                    dtmf_buf = ""
                    actions.append("DTMF_COMPLETE")
                else:
                    dtmf_buf += digit
                    if len(dtmf_buf) >= expected_len:
                        verified_dtmf = dtmf_buf
                        dtmf_buf = ""
                        actions.append("DTMF_COMPLETE")
                    else:
                        actions.append("DTMF_COLLECTING")
                continue

            if event.event_type == "USER_AUDIO":
                vad_speech = bool(event.payload.get("vad_speech", False))
                transcript = str(event.payload.get("transcript", ""))
                eot_prob = float(event.payload.get("eot_prob", 0.0))

                if self.duplex.assistant_playing and vad_speech:
                    barge = self.duplex.handle_barge_in(
                        speech_duration_ms=int(event.payload.get("speech_duration_ms", 0)),
                        vad_confidence=float(event.payload.get("vad_confidence", 0.0)),
                        partial_transcript=transcript,
                        played_ms=int(event.payload.get("played_ms", 0)),
                        memory=memory,
                    )
                    if barge:
                        actions.append("BARGE_IN_STOP")

                committed = self.duplex.process_user_audio(
                    timestamp_ms=event.timestamp_ms,
                    vad_speech=vad_speech,
                    transcript=transcript,
                    eot_prob=eot_prob,
                )
                if committed is None:
                    continue

                language = _detect_language(committed, language)
                memory.append(ConversationMessage(role="user", content=committed))

                lowered = committed.lower()
                if any(kw in lowered for kw in ("transfer", "human", "agent")):
                    final_status = "TRANSFERRED"
                    actions.append("WARM_TRANSFER")
                    transfer_summary = (
                        f"lang={language}; verified={verified_dtmf is not None}; turns={len(memory)}"
                    )
                    break

                asr_final_ms = int(event.payload.get("asr_final_ms", 220))
                llm_ttft_ms = int(event.payload.get("llm_ttft_ms", 320))
                tts_ttfb_ms = int(event.payload.get("tts_ttfb_ms", 180))
                tool_latency_ms = int(event.payload.get("tool_latency_ms", 0))
                spec = event.payload.get("speculative_transcript")

                spec_hit = (
                    isinstance(spec, str)
                    and spec.strip().lower() == committed.strip().lower()
                )
                used_filler = tool_latency_ms > self.config.filler_threshold_ms

                if used_filler:
                    ttfa_ms = asr_final_ms + tts_ttfb_ms
                else:
                    effective_ttft = 0 if spec_hit else llm_ttft_ms
                    ttfa_ms = asr_final_ms + tool_latency_ms + effective_ttft + tts_ttfb_ms
                ttfa_history.append(ttfa_ms)

                raw_tokens = llm_responder(committed, language, memory)
                spoken_tokens = [
                    _apply_pronunciation(tok, self.config.pronunciation_dict)
                    for tok in raw_tokens
                ]
                chunks = _chunk_tokens(spoken_tokens, min_chunk_chars=12)
                if used_filler:
                    chunks.insert(0, self.config.filler_phrase)
                tts_chunks_emitted.extend(chunks)

                full_reply = " ".join(chunks)
                words = full_reply.split()
                alignments = [
                    WordTiming(word=w, start_ms=idx * 150, end_ms=(idx + 1) * 150)
                    for idx, w in enumerate(words)
                ]
                self.duplex.start_assistant_playback(full_reply, alignments, memory)
                actions.append("ASSISTANT_RESPONSE")

        per_min = (
            self.config.rate_card.telephony_per_min
            + self.config.rate_card.asr_per_min
            + self.config.rate_card.llm_per_min
            + self.config.rate_card.tts_per_min
        )
        total_cost_usd = ((Decimal(duration_seconds) / Decimal(60)) * per_min).quantize(
            _QUANT, rounding=ROUND_HALF_UP
        )
        max_ttfa = max(ttfa_history, default=0)
        all_within = all(val <= self.config.max_ttfa_ms for val in ttfa_history)
        truncated_turns = sum(1 for msg in memory if msg.truncated)

        return AgentSessionSummary(
            session_id=session_id,
            final_status=final_status,
            language=language,
            total_cost_usd=total_cost_usd,
            max_ttfa_ms_observed=max_ttfa,
            all_within_ttfa_budget=all_within,
            truncated_turns=truncated_turns,
            memory=memory,
            actions=actions,
            tts_chunks_emitted=tts_chunks_emitted,
            verified_dtmf=verified_dtmf,
            transfer_summary=transfer_summary,
        )


def run_boss_eval_suite(
    cases: list[BossEvalCase],
    config: VoiceRuntimeConfig,
    llm_responder: Callable[[str, str, list[ConversationMessage]], list[str]],
) -> dict[str, object]:
    """Execute BossEvalCase scenarios and return total/passed/failed/pass_rate/results."""
    runtime = VoiceAgentRuntime(config)
    results: list[dict[str, object]] = []
    passed = 0

    for case in cases:
        summary = runtime.run_session(
            session_id=case.case_id,
            events=case.events,
            duration_seconds=case.duration_seconds,
            llm_responder=llm_responder,
        )
        ok = (
            summary.final_status == case.expected_status
            and summary.language == case.expected_language
            and summary.max_ttfa_ms_observed <= case.max_ttfa_ms
        )
        if ok:
            passed += 1
        results.append(
            {
                "case_id": case.case_id,
                "passed": ok,
                "final_status": summary.final_status,
                "language": summary.language,
                "max_ttfa_ms_observed": summary.max_ttfa_ms_observed,
            }
        )

    total = len(cases)
    return {
        "total": total,
        "passed": passed,
        "failed": total - passed,
        "pass_rate": (passed / total) if total > 0 else 0.0,
        "results": results,
    }
