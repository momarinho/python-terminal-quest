from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal


class ContextWindowExceededError(ValueError):
    """Raised when prompt tokens + max_completion_tokens exceed max_context_tokens."""


@dataclass(frozen=True)
class ContextChunk:
    """Retrieved context chunk with a relevance score."""

    chunk_id: str
    text: str
    relevance: float


@dataclass(frozen=True)
class GenerationConfig:
    """Decoding and stop-sequence configuration."""

    max_completion_tokens: int = 16
    temperature: float = 0.0
    top_k: int | None = None
    top_p: float | None = None
    stop_sequences: tuple[str, ...] = ()
    seed: int = 0


@dataclass(frozen=True)
class TokenTelemetry:
    """Per-step decoding telemetry."""

    token_id: int
    token_text: str
    logprob: float
    top_alternatives: list[tuple[str, float]]


@dataclass(frozen=True)
class EngineResponse:
    """Complete output, token usage, and confidence telemetry from Mini-LLM."""

    text: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    stop_reason: Literal["stop_sequence", "max_tokens"]
    avg_logprob: float
    confidence: float
    low_confidence: bool
    ordered_chunk_ids: list[str]
    telemetry: list[TokenTelemetry]


class MiniTokenizer:
    """Deterministic whitespace tokenizer backed by a vocabulary mapping."""

    UNK_TOKEN = "<unk>"

    def __init__(self, vocab: dict[str, int]) -> None:
        self.vocab: dict[str, int] = dict(vocab)
        if self.UNK_TOKEN not in self.vocab:
            self.vocab[self.UNK_TOKEN] = 0
        self.unk_id: int = self.vocab[self.UNK_TOKEN]
        self.id_to_token: dict[int, str] = {idx: tok for tok, idx in self.vocab.items()}

    def encode(self, text: str) -> list[int]:
        """Encode whitespace-delimited tokens into integer IDs."""
        raise NotImplementedError("Implement MiniTokenizer.encode")

    def decode(self, token_ids: list[int]) -> str:
        """Decode token IDs back into a space-joined string."""
        raise NotImplementedError("Implement MiniTokenizer.decode")

    def count_tokens(self, text: str) -> int:
        """Return len(self.encode(text))."""
        raise NotImplementedError("Implement MiniTokenizer.count_tokens")


LogitsFn = Callable[[list[int]], dict[str, float]]


class OfflineMiniLLMEngine:
    """Offline Mini-LLM decoding, context-ordering, and telemetry engine."""

    def __init__(
        self,
        tokenizer: MiniTokenizer,
        logits_fn: LogitsFn,
        *,
        max_context_tokens: int = 128,
        confidence_threshold: float = 0.5,
    ) -> None:
        raise NotImplementedError("Implement OfflineMiniLLMEngine.__init__")

    def build_prompt(
        self,
        system_prompt: str,
        chunks: Sequence[ContextChunk],
        user_query: str,
    ) -> tuple[str, list[str]]:
        """Order chunks via Lost-in-the-Middle edge placement and assemble prompt."""
        raise NotImplementedError("Implement OfflineMiniLLMEngine.build_prompt")

    def generate(
        self,
        system_prompt: str,
        chunks: Sequence[ContextChunk],
        user_query: str,
        config: GenerationConfig,
    ) -> EngineResponse:
        """Run full prompt assembly, budget check, decoding, and telemetry collection."""
        raise NotImplementedError("Implement OfflineMiniLLMEngine.generate")
