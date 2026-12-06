from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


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


def is_backchannel(transcript: str, config: EndpointConfig) -> bool:
    """Return True if non-empty transcript consists solely of backchannel tokens.

    Strip leading/trailing '.,!?' and whitespace, lowercase, and check whether the
    normalized phrase or every whitespace-separated token is in config.backchannel_words.
    """
    raise NotImplementedError("Implement is_backchannel")


def classify_incomplete_pause(transcript: str) -> str | None:
    """Classify whether transcript ends mid-entity or mid-thought.

    Returns:
        "incomplete_entity" for partial phone numbers (1-9 digits or trailing '-' after digits)
            or incomplete emails (contains '@' without local@domain.tld, or ends with ' at' / ' dot').
        "thinking_pause" for trailing hesitation/conjunction words
            ("um", "uh", "erm", "like", "so", "and", "wait").
        None otherwise.
    """
    raise NotImplementedError("Implement classify_incomplete_pause")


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
        raise NotImplementedError("Implement TurnTakingEngine.process_frame")
