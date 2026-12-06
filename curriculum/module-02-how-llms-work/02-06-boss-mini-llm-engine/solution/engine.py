from __future__ import annotations

import math
import random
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
        return [self.vocab.get(tok, self.unk_id) for tok in text.split()]

    def decode(self, token_ids: list[int]) -> str:
        """Decode token IDs back into a space-joined string."""
        return " ".join(self.id_to_token.get(idx, self.UNK_TOKEN) for idx in token_ids)

    def count_tokens(self, text: str) -> int:
        """Return len(self.encode(text))."""
        return len(self.encode(text))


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
        if max_context_tokens <= 0:
            raise ValueError("max_context_tokens must be > 0")
        if not (0.0 <= confidence_threshold <= 1.0):
            raise ValueError("confidence_threshold must be in [0.0, 1.0]")
        self.tokenizer = tokenizer
        self.logits_fn = logits_fn
        self.max_context_tokens = max_context_tokens
        self.confidence_threshold = confidence_threshold

    def build_prompt(
        self,
        system_prompt: str,
        chunks: Sequence[ContextChunk],
        user_query: str,
    ) -> tuple[str, list[str]]:
        """Order chunks via Lost-in-the-Middle edge placement and assemble prompt."""
        ranked = sorted(chunks, key=lambda c: (-c.relevance, c.chunk_id))
        front: list[ContextChunk] = []
        back: list[ContextChunk] = []
        for idx, chunk in enumerate(ranked):
            if idx % 2 == 0:
                front.append(chunk)
            else:
                back.append(chunk)
        ordered = front + list(reversed(back))
        sections = [
            section
            for section in [system_prompt, *(c.text for c in ordered), user_query]
            if section
        ]
        return "\n\n".join(sections), [c.chunk_id for c in ordered]

    def _sample_step(
        self,
        logits: dict[str, float],
        config: GenerationConfig,
        rng: random.Random,
    ) -> tuple[str, float, list[tuple[str, float]]]:
        if not logits:
            raise ValueError("logits_fn returned empty logits")

        if config.temperature == 0.0:
            winner = min(logits, key=lambda tok: (-logits[tok], tok))
            return winner, 0.0, [(winner, 0.0)]

        scaled = {tok: val / config.temperature for tok, val in logits.items()}
        max_scaled = max(scaled.values())
        exps = {tok: math.exp(val - max_scaled) for tok, val in scaled.items()}
        total_exp = sum(exps.values())
        probs = sorted(
            ((tok, val / total_exp) for tok, val in exps.items()),
            key=lambda item: (-item[1], item[0]),
        )

        if config.top_k is not None:
            probs = probs[: config.top_k]

        if config.top_p is not None:
            nucleus: list[tuple[str, float]] = []
            cumulative = 0.0
            for tok, prob in probs:
                nucleus.append((tok, prob))
                cumulative += prob
                if cumulative >= config.top_p:
                    break
            probs = nucleus

        norm_total = sum(prob for _, prob in probs)
        renorm = [(tok, prob / norm_total) for tok, prob in probs]
        top_alternatives = [(tok, math.log(prob)) for tok, prob in renorm[:2]]

        draw = rng.random()
        cumulative = 0.0
        for tok, prob in renorm:
            cumulative += prob
            if draw <= cumulative:
                return tok, math.log(prob), top_alternatives

        last_tok, last_prob = renorm[-1]
        return last_tok, math.log(last_prob), top_alternatives

    def generate(
        self,
        system_prompt: str,
        chunks: Sequence[ContextChunk],
        user_query: str,
        config: GenerationConfig,
    ) -> EngineResponse:
        """Run full prompt assembly, budget check, decoding, and telemetry collection."""
        if config.max_completion_tokens < 1:
            raise ValueError("max_completion_tokens must be >= 1")
        if config.temperature < 0.0:
            raise ValueError("temperature must be >= 0.0")
        if config.top_k is not None and config.top_k < 1:
            raise ValueError("top_k must be >= 1")
        if config.top_p is not None and not (0.0 < config.top_p <= 1.0):
            raise ValueError("top_p must be in (0.0, 1.0]")

        prompt_text, ordered_ids = self.build_prompt(system_prompt, chunks, user_query)
        prompt_ids = self.tokenizer.encode(prompt_text)
        prompt_tokens = len(prompt_ids)
        if prompt_tokens + config.max_completion_tokens > self.max_context_tokens:
            raise ContextWindowExceededError(
                f"Reserved {prompt_tokens + config.max_completion_tokens} > {self.max_context_tokens}"
            )

        stops = [s for s in config.stop_sequences if s]
        stop_set = set(stops)
        rng = random.Random(config.seed)

        generated_ids: list[int] = []
        generated_pieces: list[str] = []
        telemetry: list[TokenTelemetry] = []
        stop_reason: Literal["stop_sequence", "max_tokens"] = "max_tokens"
        final_text = ""

        for _ in range(config.max_completion_tokens):
            logits = self.logits_fn(prompt_ids + generated_ids)
            tok, lp, alts = self._sample_step(logits, config, rng)
            if tok in stop_set:
                stop_reason = "stop_sequence"
                final_text = " ".join(generated_pieces)
                break

            tok_id = self.tokenizer.vocab.get(tok, self.tokenizer.unk_id)
            generated_ids.append(tok_id)
            generated_pieces.append(tok)
            telemetry.append(
                TokenTelemetry(
                    token_id=tok_id,
                    token_text=tok,
                    logprob=lp,
                    top_alternatives=alts,
                )
            )

            joined = " ".join(generated_pieces)
            earliest_idx: int | None = None
            for stop in stops:
                idx = joined.find(stop)
                if idx != -1 and (earliest_idx is None or idx < earliest_idx):
                    earliest_idx = idx
            if earliest_idx is not None:
                final_text = joined[:earliest_idx].rstrip()
                stop_reason = "stop_sequence"
                break
            final_text = joined

        completion_tokens = len(telemetry)
        avg_lp = (
            sum(item.logprob for item in telemetry) / completion_tokens
            if completion_tokens
            else 0.0
        )
        confidence = math.exp(avg_lp) if completion_tokens else 0.0

        return EngineResponse(
            text=final_text,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            stop_reason=stop_reason,
            avg_logprob=avg_lp,
            confidence=confidence,
            low_confidence=confidence < self.confidence_threshold,
            ordered_chunk_ids=ordered_ids,
            telemetry=telemetry,
        )
