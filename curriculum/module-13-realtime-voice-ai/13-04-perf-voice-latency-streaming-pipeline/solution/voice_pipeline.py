from __future__ import annotations

from dataclasses import dataclass

_BOUNDARIES = (".", "!", "?", ";")


@dataclass(frozen=True)
class LatencyBudget:
    max_ttfa_ms: int = 800
    filler_threshold_ms: int = 350
    filler_phrase: str = "One moment while I check that for you."


@dataclass(frozen=True)
class TurnSpec:
    asr_final_ms: int
    llm_ttft_ms: int
    tts_ttfb_ms: int
    final_transcript: str
    llm_tokens: list[str]
    tool_latency_ms: int = 0
    speculative_transcript: str | None = None


@dataclass(frozen=True)
class PipelineMetrics:
    ttfa_ms: int
    speculative_hit: bool
    used_filler: bool
    tts_chunks: list[str]
    within_budget: bool


class SentenceChunker:
    """Incremental sentence/clause chunker for streaming LLM tokens into TTS."""

    def __init__(self, min_chunk_chars: int = 12) -> None:
        self.min_chunk_chars = min_chunk_chars
        self._buffer = ""

    def push_token(self, token: str) -> list[str]:
        """Append token and return any newly completed sentence chunks."""
        self._buffer += token
        stripped = self._buffer.strip()
        rstripped = self._buffer.rstrip()
        if rstripped.endswith(_BOUNDARIES) and len(stripped) >= self.min_chunk_chars:
            self._buffer = ""
            return [stripped]
        return []

    def flush(self) -> str | None:
        """Flush any remaining buffered text at end-of-stream."""
        remaining = self._buffer.strip()
        self._buffer = ""
        return remaining or None


class StreamingVoicePipeline:
    """Streaming voice pipeline meeting strict Time-to-First-Audio (TTFA) budgets."""

    def __init__(self, budget: LatencyBudget | None = None) -> None:
        self.budget = budget or LatencyBudget()

    def run_turn(self, turn_spec: TurnSpec) -> PipelineMetrics:
        """Simulate a streaming turn and return TTFA, chunking, and budget metrics."""
        speculative_hit = (
            turn_spec.speculative_transcript is not None
            and turn_spec.speculative_transcript.strip().lower()
            == turn_spec.final_transcript.strip().lower()
        )
        used_filler = turn_spec.tool_latency_ms > self.budget.filler_threshold_ms

        if used_filler:
            ttfa_ms = turn_spec.asr_final_ms + turn_spec.tts_ttfb_ms
        else:
            effective_llm_ttft = 0 if speculative_hit else turn_spec.llm_ttft_ms
            ttfa_ms = (
                turn_spec.asr_final_ms
                + turn_spec.tool_latency_ms
                + effective_llm_ttft
                + turn_spec.tts_ttfb_ms
            )

        chunker = SentenceChunker(min_chunk_chars=12)
        tts_chunks: list[str] = []
        if used_filler:
            tts_chunks.append(self.budget.filler_phrase)
        for token in turn_spec.llm_tokens:
            tts_chunks.extend(chunker.push_token(token))
        tail = chunker.flush()
        if tail:
            tts_chunks.append(tail)

        return PipelineMetrics(
            ttfa_ms=ttfa_ms,
            speculative_hit=speculative_hit,
            used_filler=used_filler,
            tts_chunks=tts_chunks,
            within_budget=ttfa_ms <= self.budget.max_ttfa_ms,
        )
