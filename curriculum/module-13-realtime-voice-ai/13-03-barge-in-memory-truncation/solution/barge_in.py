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


def _is_backchannel_text(text: str, words: frozenset[str]) -> bool:
    cleaned = " ".join(text.strip().lower().split()).strip(".,!?")
    if not cleaned:
        return False
    if cleaned in words:
        return True
    tokens = [tok.strip(".,!?") for tok in cleaned.split()]
    return bool(tokens) and all(tok in words for tok in tokens)


def truncate_to_spoken_offset(alignments: list[WordTiming], played_ms: int) -> str:
    """Return space-joined words whose start_ms < played_ms ('' if played_ms <= 0)."""
    if played_ms <= 0:
        return ""
    return " ".join(item.word for item in alignments if item.start_ms < played_ms)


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
        if event.vad_confidence < self.config.min_confidence:
            return BargeInResult(
                action="IGNORE_NOISE",
                playback_state=self.playback_state,
                stop_playback=False,
                resume_playback=False,
                reason="low_confidence_noise",
            )

        if _is_backchannel_text(event.partial_transcript, self.config.backchannel_words):
            return BargeInResult(
                action="IGNORE_NOISE",
                playback_state=self.playback_state,
                stop_playback=False,
                resume_playback=False,
                reason="backchannel_during_playback",
            )

        if event.speech_duration_ms < self.config.min_speech_ms:
            self.playback_state = PlaybackState.PAUSED_SUSPECT
            return BargeInResult(
                action="DUCK_AND_WAIT",
                playback_state=self.playback_state,
                stop_playback=False,
                resume_playback=False,
                reason="suspect_interruption",
            )

        self.playback_state = PlaybackState.STOPPED
        truncated = truncate_to_spoken_offset(self._active_alignments, event.played_ms)
        if self.memory and self.memory[-1].role == "assistant":
            self.memory[-1].content = truncated
            self.memory[-1].truncated = True
            self.memory[-1].spoken_ms = event.played_ms
        self._active_alignments = []
        return BargeInResult(
            action="BARGE_IN_STOP",
            playback_state=self.playback_state,
            stop_playback=True,
            resume_playback=False,
            truncated_text=truncated,
            reason="confirmed_barge_in",
        )

    def check_false_interruption_recovery(self, silence_since_suspect_ms: int) -> BargeInResult:
        """Resume playback if PAUSED_SUSPECT and silence >= false_interruption_resume_ms."""
        if (
            self.playback_state == PlaybackState.PAUSED_SUSPECT
            and silence_since_suspect_ms >= self.config.false_interruption_resume_ms
        ):
            self.playback_state = PlaybackState.PLAYING
            return BargeInResult(
                action="RESUME_PLAYBACK",
                playback_state=self.playback_state,
                stop_playback=False,
                resume_playback=True,
                reason="false_interruption_recovered",
            )
        return BargeInResult(
            action="DUCK_AND_WAIT" if self.playback_state == PlaybackState.PAUSED_SUSPECT else "IGNORE_NOISE",
            playback_state=self.playback_state,
            stop_playback=False,
            resume_playback=False,
            reason="awaiting_recovery",
        )

    def finish_assistant_turn(self) -> None:
        """Mark playback complete when no barge-in occurred."""
        self.playback_state = PlaybackState.IDLE
        self._active_alignments = []
