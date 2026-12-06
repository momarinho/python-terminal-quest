from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import StrEnum

_COMPLETE_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_FILLER_WORDS = frozenset({"um", "uh", "erm", "like", "so", "and", "wait"})


class TurnState(StrEnum):
    LISTENING = "LISTENING"
    SPEAKING = "SPEAKING"
    THINKING_PAUSE = "THINKING_PAUSE"
    COMMITTED = "COMMITTED"


class EndpointMode(StrEnum):
    SILENCE_ONLY = "SILENCE_ONLY"
    SEMANTIC_HYBRID = "SEMANTIC_HYBRID"


@dataclass(frozen=True)
class AudioFrame:
    timestamp_ms: int
    vad_speech: bool
    transcript: str = ""
    is_final: bool = False
    eot_prob: float = 0.0


@dataclass(frozen=True)
class EndpointConfig:
    base_silence_ms: int = 500
    thinking_pause_ms: int = 1200
    incomplete_entity_ms: int = 1600
    semantic_eot_threshold: float = 0.82
    semantic_fast_silence_ms: int = 220
    backchannel_words: frozenset[str] = field(
        default_factory=lambda: frozenset(
            {"mm-hmm", "mmhmm", "uh-huh", "yeah", "yep", "right", "okay", "ok"}
        )
    )


@dataclass(frozen=True)
class TurnDecision:
    """Decision returned for each processed AudioFrame.

    action: "CONTINUE_LISTENING" | "WAIT_LONGER" | "IGNORE_BACKCHANNEL" | "COMMIT_TURN"
    reason: "idle" | "speech_active" | "backchannel_filtered" | "incomplete_entity" |
            "thinking_pause" | "waiting_silence" | "eot_committed"
    """

    state: TurnState
    action: str
    effective_timeout_ms: int
    committed_transcript: str | None = None
    reason: str = ""


def _normalize_text(text: str) -> str:
    cleaned = " ".join(text.strip().lower().split())
    return cleaned.strip(".,!?")


def is_backchannel(transcript: str, config: EndpointConfig) -> bool:
    """Return True if non-empty transcript consists solely of backchannel tokens."""
    normalized = _normalize_text(transcript)
    if not normalized:
        return False
    if normalized in config.backchannel_words:
        return True
    tokens = [tok.strip(".,!?") for tok in normalized.split()]
    return bool(tokens) and all(tok in config.backchannel_words for tok in tokens)


def classify_incomplete_pause(transcript: str) -> str | None:
    """Classify whether transcript ends mid-entity or mid-thought."""
    stripped = transcript.strip()
    if not stripped:
        return None
    lowered = stripped.lower()

    # Check incomplete email first
    if "@" in lowered and not _COMPLETE_EMAIL_RE.search(stripped):
        return "incomplete_entity"
    if lowered.endswith((" at", " dot")):
        return "incomplete_entity"

    # Check incomplete phone number (1-9 digits or trailing hyphen after digits)
    digits = [ch for ch in stripped if ch.isdigit()]
    if 1 <= len(digits) <= 9:
        return "incomplete_entity"
    if digits and stripped.endswith("-"):
        return "incomplete_entity"

    # Check trailing hesitation/conjunction words
    last_token = lowered.split()[-1].strip(".,!?")
    if last_token in _FILLER_WORDS:
        return "thinking_pause"

    return None


class TurnTakingEngine:
    """Deterministic turn-taking and dynamic endpointing state machine."""

    def __init__(
        self,
        config: EndpointConfig | None = None,
        mode: EndpointMode = EndpointMode.SEMANTIC_HYBRID,
    ) -> None:
        self.config = config or EndpointConfig()
        self.mode = mode
        self.reset()

    def reset(self) -> None:
        """Reset internal turn state back to LISTENING."""
        self.state = TurnState.LISTENING
        self._last_speech_ms: int | None = None
        self._speech_started = False
        self._buffer_transcript = ""

    def process_frame(self, frame: AudioFrame) -> TurnDecision:
        """Advance state machine by one AudioFrame and return a TurnDecision."""
        if frame.transcript.strip():
            self._buffer_transcript = frame.transcript.strip()

        if frame.vad_speech:
            self._last_speech_ms = frame.timestamp_ms
            self._speech_started = True
            self.state = TurnState.SPEAKING
            return TurnDecision(
                state=self.state,
                action="CONTINUE_LISTENING",
                effective_timeout_ms=self.config.base_silence_ms,
                committed_transcript=None,
                reason="speech_active",
            )

        if not self._speech_started or self._last_speech_ms is None:
            self.state = TurnState.LISTENING
            return TurnDecision(
                state=self.state,
                action="CONTINUE_LISTENING",
                effective_timeout_ms=self.config.base_silence_ms,
                committed_transcript=None,
                reason="idle",
            )

        silence_ms = max(0, frame.timestamp_ms - self._last_speech_ms)

        if is_backchannel(self._buffer_transcript, self.config):
            if silence_ms >= self.config.base_silence_ms:
                self.reset()
                return TurnDecision(
                    state=TurnState.LISTENING,
                    action="IGNORE_BACKCHANNEL",
                    effective_timeout_ms=self.config.base_silence_ms,
                    committed_transcript=None,
                    reason="backchannel_filtered",
                )
            self.state = TurnState.SPEAKING
            return TurnDecision(
                state=self.state,
                action="CONTINUE_LISTENING",
                effective_timeout_ms=self.config.base_silence_ms,
                committed_transcript=None,
                reason="waiting_silence",
            )

        pause_class: str | None = None
        if self.mode == EndpointMode.SILENCE_ONLY:
            effective_timeout_ms = self.config.base_silence_ms
        else:
            pause_class = classify_incomplete_pause(self._buffer_transcript)
            if pause_class == "incomplete_entity":
                effective_timeout_ms = self.config.incomplete_entity_ms
            elif pause_class == "thinking_pause":
                effective_timeout_ms = self.config.thinking_pause_ms
            elif frame.eot_prob >= self.config.semantic_eot_threshold:
                effective_timeout_ms = self.config.semantic_fast_silence_ms
            else:
                effective_timeout_ms = self.config.base_silence_ms

        if silence_ms >= effective_timeout_ms:
            committed = self._buffer_transcript
            self.reset()
            self.state = TurnState.COMMITTED
            return TurnDecision(
                state=TurnState.COMMITTED,
                action="COMMIT_TURN",
                effective_timeout_ms=effective_timeout_ms,
                committed_transcript=committed,
                reason="eot_committed",
            )

        if pause_class in ("incomplete_entity", "thinking_pause"):
            self.state = TurnState.THINKING_PAUSE
            reason = pause_class
        else:
            self.state = TurnState.SPEAKING
            reason = "waiting_silence"

        return TurnDecision(
            state=self.state,
            action="WAIT_LONGER",
            effective_timeout_ms=effective_timeout_ms,
            committed_transcript=None,
            reason=reason,
        )
