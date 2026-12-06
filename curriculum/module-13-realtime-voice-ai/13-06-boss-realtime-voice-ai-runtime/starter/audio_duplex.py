from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class TurnState(StrEnum):
    LISTENING = "LISTENING"
    SPEAKING = "SPEAKING"
    THINKING_PAUSE = "THINKING_PAUSE"
    COMMITTED = "COMMITTED"


@dataclass(frozen=True)
class WordTiming:
    word: str
    start_ms: int
    end_ms: int


@dataclass
class ConversationMessage:
    role: str
    content: str
    truncated: bool = False
    spoken_ms: int | None = None


@dataclass(frozen=True)
class DuplexConfig:
    base_silence_ms: int = 500
    thinking_pause_ms: int = 1200
    incomplete_entity_ms: int = 1600
    semantic_eot_threshold: float = 0.82
    semantic_fast_silence_ms: int = 220
    barge_in_min_speech_ms: int = 220
    barge_in_min_confidence: float = 0.65
    backchannel_words: frozenset[str] = field(
        default_factory=lambda: frozenset(
            {"mm-hmm", "mmhmm", "uh-huh", "yeah", "yep", "right", "okay", "ok"}
        )
    )


class DuplexAudioController:
    """Combined dynamic endpointing and full-duplex barge-in controller."""

    def __init__(self, config: DuplexConfig | None = None) -> None:
        self.config = config or DuplexConfig()
        self.turn_state = TurnState.LISTENING
        self.assistant_playing = False
        self._last_speech_ms: int | None = None
        self._speech_started = False
        self._buffer_transcript = ""
        self._active_alignments: list[WordTiming] = []

    def is_backchannel(self, text: str) -> bool:
        """Return True if non-empty text consists solely of backchannel words."""
        raise NotImplementedError("Implement DuplexAudioController.is_backchannel")

    def has_incomplete_entity(self, text: str) -> str | None:
        """Return 'incomplete_entity', 'thinking_pause', or None."""
        raise NotImplementedError("Implement DuplexAudioController.has_incomplete_entity")

    def process_user_audio(
        self,
        timestamp_ms: int,
        vad_speech: bool,
        transcript: str = "",
        eot_prob: float = 0.0,
    ) -> str | None:
        """Advance turn-taking state; return committed transcript or None."""
        raise NotImplementedError("Implement DuplexAudioController.process_user_audio")

    def start_assistant_playback(
        self,
        text: str,
        alignments: list[WordTiming],
        memory: list[ConversationMessage],
    ) -> None:
        """Append assistant message to memory and mark assistant_playing = True."""
        memory.append(ConversationMessage(role="assistant", content=text))
        self._active_alignments = list(alignments)
        self.assistant_playing = True

    def handle_barge_in(
        self,
        speech_duration_ms: int,
        vad_confidence: float,
        partial_transcript: str,
        played_ms: int,
        memory: list[ConversationMessage],
    ) -> bool:
        """Return True and truncate memory to start_ms < played_ms on real barge-in."""
        raise NotImplementedError("Implement DuplexAudioController.handle_barge_in")
