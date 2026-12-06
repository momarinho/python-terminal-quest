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
        cleaned = " ".join(text.strip().lower().split()).strip(".,!?")
        if not cleaned:
            return False
        if cleaned in self.config.backchannel_words:
            return True
        tokens = [tok.strip(".,!?") for tok in cleaned.split()]
        return bool(tokens) and all(tok in self.config.backchannel_words for tok in tokens)

    def has_incomplete_entity(self, text: str) -> str | None:
        """Return 'incomplete_entity', 'thinking_pause', or None."""
        stripped = text.strip()
        if not stripped:
            return None
        lowered = stripped.lower()
        if "@" in lowered and not _COMPLETE_EMAIL_RE.search(stripped):
            return "incomplete_entity"
        if lowered.endswith((" at", " dot")):
            return "incomplete_entity"
        digits = [ch for ch in stripped if ch.isdigit()]
        if 1 <= len(digits) <= 9:
            return "incomplete_entity"
        if digits and stripped.endswith("-"):
            return "incomplete_entity"
        last_token = lowered.split()[-1].strip(".,!?")
        if last_token in _FILLER_WORDS:
            return "thinking_pause"
        return None

    def process_user_audio(
        self,
        timestamp_ms: int,
        vad_speech: bool,
        transcript: str = "",
        eot_prob: float = 0.0,
    ) -> str | None:
        """Advance turn-taking state; return committed transcript or None."""
        if transcript.strip():
            self._buffer_transcript = transcript.strip()

        if vad_speech:
            self._last_speech_ms = timestamp_ms
            self._speech_started = True
            self.turn_state = TurnState.SPEAKING
            return None

        if not self._speech_started or self._last_speech_ms is None:
            self.turn_state = TurnState.LISTENING
            return None

        silence_ms = max(0, timestamp_ms - self._last_speech_ms)

        if self.is_backchannel(self._buffer_transcript):
            if silence_ms >= self.config.base_silence_ms:
                self._last_speech_ms = None
                self._speech_started = False
                self._buffer_transcript = ""
                self.turn_state = TurnState.LISTENING
            return None

        pause_kind = self.has_incomplete_entity(self._buffer_transcript)
        if pause_kind == "incomplete_entity":
            timeout_ms = self.config.incomplete_entity_ms
        elif pause_kind == "thinking_pause":
            timeout_ms = self.config.thinking_pause_ms
        elif eot_prob >= self.config.semantic_eot_threshold:
            timeout_ms = self.config.semantic_fast_silence_ms
        else:
            timeout_ms = self.config.base_silence_ms

        if silence_ms >= timeout_ms:
            committed = self._buffer_transcript
            self._last_speech_ms = None
            self._speech_started = False
            self._buffer_transcript = ""
            self.turn_state = TurnState.COMMITTED
            return committed

        self.turn_state = (
            TurnState.THINKING_PAUSE
            if pause_kind is not None
            else TurnState.SPEAKING
        )
        return None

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
        if not self.assistant_playing:
            return False
        if vad_confidence < self.config.barge_in_min_confidence:
            return False
        if self.is_backchannel(partial_transcript):
            return False
        if speech_duration_ms < self.config.barge_in_min_speech_ms:
            return False

        self.assistant_playing = False
        truncated_text = (
            ""
            if played_ms <= 0
            else " ".join(w.word for w in self._active_alignments if w.start_ms < played_ms)
        )
        for msg in reversed(memory):
            if msg.role == "assistant":
                msg.content = truncated_text
                msg.truncated = True
                msg.spoken_ms = played_ms
                break
        self._active_alignments = []
        return True
