from __future__ import annotations

from dataclasses import dataclass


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
    """Incremental sentence/clause chunker for streaming LLM tokens into TTS.

    Emits a chunk when buffer.rstrip() ends with '.', '!', '?', or ';'
    AND len(buffer.strip()) >= min_chunk_chars.
    """

    def __init__(self, min_chunk_chars: int = 12) -> None:
        self.min_chunk_chars = min_chunk_chars
        self._buffer = ""

    def push_token(self, token: str) -> list[str]:
        """Append token and return any newly completed sentence chunks."""
        raise NotImplementedError("Implement SentenceChunker.push_token")

    def flush(self) -> str | None:
        """Flush any remaining buffered text at end-of-stream."""
        raise NotImplementedError("Implement SentenceChunker.flush")


class StreamingVoicePipeline:
    """Streaming voice pipeline meeting strict Time-to-First-Audio (TTFA) budgets."""

    def __init__(self, budget: LatencyBudget | None = None) -> None:
        self.budget = budget or LatencyBudget()

    def run_turn(self, turn_spec: TurnSpec) -> PipelineMetrics:
        """Simulate a streaming turn and return TTFA, chunking, and budget metrics.

        Rules:
        1. speculative_hit is True iff speculative_transcript is not None and
           speculative_transcript.strip().lower() == final_transcript.strip().lower().
        2. used_filler is True iff tool_latency_ms > budget.filler_threshold_ms.
        3. If used_filler:
             - prepend budget.filler_phrase to tts_chunks
             - ttfa_ms = asr_final_ms + tts_ttfb_ms
           Else:
             - effective_llm_ttft = 0 if speculative_hit else llm_ttft_ms
             - ttfa_ms = asr_final_ms + tool_latency_ms + effective_llm_ttft + tts_ttfb_ms
        4. Chunk turn_spec.llm_tokens via SentenceChunker(min_chunk_chars=12) + flush().
        5. within_budget = ttfa_ms <= budget.max_ttfa_ms.
        """
        raise NotImplementedError("Implement StreamingVoicePipeline.run_turn")
