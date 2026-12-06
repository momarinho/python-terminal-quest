from __future__ import annotations

import math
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
    """Convert raw logits into normalized log-probabilities at the given temperature."""
    if not logits:
        raise ValueError("logits must be non-empty")
    if temperature < 0.0:
        raise ValueError("temperature must be >= 0.0")

    if temperature == 0.0:
        winner = min(logits, key=lambda tok: (-logits[tok], tok))
        return {tok: (0.0 if tok == winner else float("-inf")) for tok in logits}

    scaled = {tok: val / temperature for tok, val in logits.items()}
    max_scaled = max(scaled.values())
    sum_exp = sum(math.exp(val - max_scaled) for val in scaled.values())
    log_z = max_scaled + math.log(sum_exp)
    return {tok: val - log_z for tok, val in scaled.items()}


def filter_top_k_top_p(
    logits: dict[str, float],
    *,
    temperature: float = 1.0,
    top_k: int | None = None,
    top_p: float | None = None,
) -> dict[str, float]:
    """Apply temperature scaling, top-k, and top-p (nucleus) filtering."""
    if temperature <= 0.0:
        raise ValueError("temperature must be > 0.0 for top-k/top-p filtering")
    if top_k is not None and top_k < 1:
        raise ValueError("top_k must be >= 1")
    if top_p is not None and not (0.0 < top_p <= 1.0):
        raise ValueError("top_p must be in (0.0, 1.0]")

    logprobs = logits_to_logprobs(logits, temperature=temperature)
    probs = [(tok, math.exp(lp)) for tok, lp in logprobs.items()]
    probs.sort(key=lambda item: (-item[1], item[0]))

    if top_k is not None:
        probs = probs[:top_k]

    if top_p is not None:
        nucleus: list[tuple[str, float]] = []
        cumulative = 0.0
        for tok, prob in probs:
            nucleus.append((tok, prob))
            cumulative += prob
            if cumulative >= top_p:
                break
        probs = nucleus

    total_prob = sum(prob for _, prob in probs)
    return {tok: prob / total_prob for tok, prob in probs}


def sample_next_token(
    logits: dict[str, float],
    *,
    temperature: float = 1.0,
    top_k: int | None = None,
    top_p: float | None = None,
    rng: random.Random | None = None,
) -> tuple[str, float]:
    """Select the next token and its log-probability."""
    if not logits:
        raise ValueError("logits must be non-empty")
    if temperature < 0.0:
        raise ValueError("temperature must be >= 0.0")

    if temperature == 0.0:
        winner = min(logits, key=lambda tok: (-logits[tok], tok))
        return winner, 0.0

    probs = filter_top_k_top_p(
        logits, temperature=temperature, top_k=top_k, top_p=top_p
    )
    ordered = sorted(probs.items(), key=lambda item: (-item[1], item[0]))
    generator = rng if rng is not None else random.Random(0)
    draw = generator.random()
    cumulative = 0.0
    for tok, prob in ordered:
        cumulative += prob
        if draw <= cumulative:
            return tok, math.log(prob)
    last_tok, last_prob = ordered[-1]
    return last_tok, math.log(last_prob)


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
    if max_tokens < 1:
        raise ValueError("max_tokens must be >= 1")

    stop_set = set(stop_tokens)
    prefix = list(prompt_tokens)
    tokens: list[str] = []
    steps: list[TokenStep] = []
    stop_reason: Literal["stop_token", "max_tokens"] = "max_tokens"

    for _ in range(max_tokens):
        logits = next_logits_fn(prefix + tokens)
        tok, lp = sample_next_token(
            logits,
            temperature=temperature,
            top_k=top_k,
            top_p=top_p,
            rng=rng,
        )
        if tok in stop_set:
            stop_reason = "stop_token"
            break
        tokens.append(tok)
        steps.append(TokenStep(token=tok, logprob=lp))

    cumulative_lp = sum(step.logprob for step in steps)
    avg_lp = cumulative_lp / len(steps) if steps else 0.0
    confidence = math.exp(avg_lp) if steps else 0.0

    return GenerationResult(
        tokens=tokens,
        text="".join(tokens),
        steps=steps,
        cumulative_logprob=cumulative_lp,
        avg_logprob=avg_lp,
        confidence=confidence,
        stop_reason=stop_reason,
    )


def beam_search(
    prompt_tokens: Sequence[str],
    next_logits_fn: NextTokenLogitsFn,
    *,
    beam_width: int,
    max_tokens: int,
    stop_tokens: Sequence[str] = (),
) -> list[BeamCandidate]:
    """Run deterministic beam search using temperature=1.0 log-probabilities."""
    if beam_width < 1:
        raise ValueError("beam_width must be >= 1")
    if max_tokens < 1:
        raise ValueError("max_tokens must be >= 1")

    stop_set = set(stop_tokens)
    prefix = list(prompt_tokens)
    beams: list[BeamCandidate] = [
        BeamCandidate(tokens=[], text="", cumulative_logprob=0.0, finished=False)
    ]

    for _ in range(max_tokens):
        candidates: list[BeamCandidate] = []
        for beam in beams:
            if beam.finished:
                candidates.append(beam)
                continue
            logprobs = logits_to_logprobs(
                next_logits_fn(prefix + beam.tokens), temperature=1.0
            )
            for tok, lp in logprobs.items():
                if math.isinf(lp):
                    continue
                if tok in stop_set:
                    candidates.append(
                        BeamCandidate(
                            tokens=list(beam.tokens),
                            text=beam.text,
                            cumulative_logprob=beam.cumulative_logprob + lp,
                            finished=True,
                        )
                    )
                else:
                    new_tokens = beam.tokens + [tok]
                    candidates.append(
                        BeamCandidate(
                            tokens=new_tokens,
                            text="".join(new_tokens),
                            cumulative_logprob=beam.cumulative_logprob + lp,
                            finished=False,
                        )
                    )

        candidates.sort(
            key=lambda c: (-c.cumulative_logprob, tuple(c.tokens), not c.finished)
        )
        beams = candidates[:beam_width]
        if all(b.finished for b in beams):
            break

    beams.sort(key=lambda c: (-c.cumulative_logprob, tuple(c.tokens)))
    return beams
