from __future__ import annotations

import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

NextTokenLogitsFn = Callable[[list[str]], dict[str, float]]


@dataclass(frozen=True)
class TokenStep:
    """Single generated token and its log-probability."""

    token: str
    logprob: float


@dataclass(frozen=True)
class GenerationResult:
    """Output and logprob confidence telemetry from autoregressive decoding."""

    tokens: list[str]
    text: str
    steps: list[TokenStep]
    cumulative_logprob: float
    avg_logprob: float
    confidence: float
    stop_reason: Literal["stop_token", "max_tokens"]


@dataclass(frozen=True)
class BeamCandidate:
    """Candidate sequence tracked during beam search."""

    tokens: list[str]
    text: str
    cumulative_logprob: float
    finished: bool


def logits_to_logprobs(
    logits: dict[str, float],
    temperature: float = 1.0,
) -> dict[str, float]:
    """Convert raw logits into normalized log-probabilities at the given temperature.

    Raises ValueError if logits is empty or temperature < 0.0.
    For temperature == 0.0, assigns 0.0 to the greedy winner (ties broken lexicographically)
    and float('-inf') to all other tokens.
    """
    raise NotImplementedError("Implement logits_to_logprobs")


def filter_top_k_top_p(
    logits: dict[str, float],
    *,
    temperature: float = 1.0,
    top_k: int | None = None,
    top_p: float | None = None,
) -> dict[str, float]:
    """Apply temperature scaling, top-k, and top-p (nucleus) filtering, returning renormalized probabilities.

    Raises ValueError if logits is empty, temperature <= 0.0, top_k < 1, or top_p not in (0.0, 1.0].
    """
    raise NotImplementedError("Implement filter_top_k_top_p")


def sample_next_token(
    logits: dict[str, float],
    *,
    temperature: float = 1.0,
    top_k: int | None = None,
    top_p: float | None = None,
    rng: random.Random | None = None,
) -> tuple[str, float]:
    """Select the next token and its log-probability."""
    raise NotImplementedError("Implement sample_next_token")


def generate_greedy_or_sampled(
    prompt_tokens: Sequence[str],
    next_logits_fn: NextTokenLogitsFn,
    *,
    max_tokens: int,
    temperature: float = 0.0,
    top_k: int | None = None,
    top_p: float | None = None,
    stop_tokens: Sequence[str] = (),
    rng: random.Random | None = None,
) -> GenerationResult:
    """Run autoregressive generation with stop-token halting and logprob confidence telemetry."""
    raise NotImplementedError("Implement generate_greedy_or_sampled")


def beam_search(
    prompt_tokens: Sequence[str],
    next_logits_fn: NextTokenLogitsFn,
    *,
    beam_width: int,
    max_tokens: int,
    stop_tokens: Sequence[str] = (),
) -> list[BeamCandidate]:
    """Run deterministic beam search using temperature=1.0 log-probabilities."""
    raise NotImplementedError("Implement beam_search")
