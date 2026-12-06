from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class PlaybackState(StrEnum):
    IDLE = "IDLE"
    PLAYING = "PLAYING"
    PAUSED_SUSPECT = "PAUSED_SUSPECT"
    STOPPED = "STOPPED"


@dataclass(frozen=True)
class WordTiming:
    word: str
    start_ms: int
    end_ms: int


@dataclass
class ConversationTurn:
    role: str
    content: str
    truncated: bool = False
    spoken_ms: int | None = None


@dataclass(frozen=True)
class BargeInConfig:
    min_speech_ms: int = 220
    min_confidence: float = 0.65
    false_interruption_resume_ms: int = 400
    backchannel_words: frozenset[str] = field(
        default_factory=lambda: frozenset(
            {"mm-hmm", "mmhmm", "uh-huh", "yeah", "yep", "right", "okay", "ok"}
        )
    )


@dataclass(frozen=True)
class InterruptionEvent:
    timestamp_ms: int
    speech_duration_ms: int
    vad_confidence: float
    partial_transcript: str = ""
    played_ms: int = 0


@dataclass(frozen=True)
class BargeInResult:
    """Result of evaluating an interruption or recovery tick.

    action: "IGNORE_NOISE" | "DUCK_AND_WAIT" | "RESUME_PLAYBACK" | "BARGE_IN_STOP"
    """

    action: str
    playback_state: PlaybackState
    stop_playback: bool
    resume_playback: bool
    truncated_text: str | None = None
    reason: str = ""


def truncate_to_spoken_offset(alignments: list[WordTiming], played_ms: int) -> str:
    """Return space-joined words whose start_ms < played_ms ('' if played_ms <= 0)."""
    raise NotImplementedError("Implement truncate_to_spoken_offset")


class BargeInEngine:
    """Full-duplex barge-in and conversational memory truncation engine."""

    def __init__(self, config: BargeInConfig | None = None) -> None:
        self.config = config or BargeInConfig()
        self.playback_state = PlaybackState.IDLE
        self.memory: list[ConversationTurn] = []
        self._active_alignments: list[WordTiming] = []

    def start_assistant_turn(self, full_text: str, alignments: list[WordTiming]) -> None:
        """Register an active assistant response and enter PLAYING state."""
        self.memory.append(ConversationTurn(role="assistant", content=full_text))
        self._active_alignments = list(alignments)
        self.playback_state = PlaybackState.PLAYING

    def handle_interruption(self, event: InterruptionEvent) -> BargeInResult:
        """Evaluate an incoming VAD/transcript event during assistant playback."""
        raise NotImplementedError("Implement BargeInEngine.handle_interruption")

    def check_false_interruption_recovery(self, silence_since_suspect_ms: int) -> BargeInResult:
        """Resume playback if PAUSED_SUSPECT and silence >= false_interruption_resume_ms."""
        raise NotImplementedError("Implement BargeInEngine.check_false_interruption_recovery")

    def finish_assistant_turn(self) -> None:
        """Mark playback complete when no barge-in occurred."""
        self.playback_state = PlaybackState.IDLE
        self._active_alignments = []
