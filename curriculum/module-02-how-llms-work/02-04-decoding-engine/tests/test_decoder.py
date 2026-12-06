import math
import random

import pytest
from decoder import (
    beam_search,
    filter_top_k_top_p,
    generate_greedy_or_sampled,
    logits_to_logprobs,
)


def test_logits_to_logprobs_and_greedy_zero_temp() -> None:
    lps = logits_to_logprobs({"a": 2.0, "b": 1.0}, temperature=1.0)
    assert math.exp(lps["a"]) + math.exp(lps["b"]) == pytest.approx(1.0)

    greedy = logits_to_logprobs({"b": 3.0, "a": 3.0, "c": 1.0}, temperature=0.0)
    assert greedy["a"] == 0.0
    assert math.isinf(greedy["b"]) and greedy["b"] < 0


def test_filter_top_k_and_top_p() -> None:
    logits = {"a": 3.0, "b": 2.0, "c": 1.0, "d": -5.0}
    filtered = filter_top_k_top_p(logits, temperature=1.0, top_k=3, top_p=0.8)
    assert set(filtered.keys()) <= {"a", "b", "c"}
    assert "d" not in filtered
    assert sum(filtered.values()) == pytest.approx(1.0)


def test_generate_stop_token_and_confidence() -> None:
    def next_fn(seq: list[str]) -> dict[str, float]:
        if len(seq) == 1:
            return {"hello": 4.0, "bye": 0.0}
        if len(seq) == 2:
            return {" world": 4.0, "x": 0.0}
        return {"<eos>": 5.0, "more": 0.0}

    res = generate_greedy_or_sampled(
        ["<bos>"],
        next_fn,
        max_tokens=5,
        temperature=0.0,
        stop_tokens=["<eos>"],
    )
    assert res.tokens == ["hello", " world"]
    assert res.text == "hello world"
    assert res.stop_reason == "stop_token"
    assert res.confidence == pytest.approx(1.0)


def test_sampled_generation_is_deterministic_with_rng() -> None:
    def next_fn(seq: list[str]) -> dict[str, float]:
        return {"a": 1.0, "b": 1.0, "c": 0.5}

    r1 = generate_greedy_or_sampled(
        [], next_fn, max_tokens=4, temperature=1.0, top_k=2, rng=random.Random(42)
    )
    r2 = generate_greedy_or_sampled(
        [], next_fn, max_tokens=4, temperature=1.0, top_k=2, rng=random.Random(42)
    )
    assert r1.tokens == r2.tokens
    assert r1.stop_reason == "max_tokens"


def test_beam_search_prefers_higher_cumulative_path() -> None:
    # Greedy picks "A" (logprob ~ -0.51) -> "bad" (logprob ~ -2.30) = -2.81
    # Beam keeps "B" (logprob ~ -0.92) -> "great" (logprob ~ -0.05) = -0.97
    def next_fn(seq: list[str]) -> dict[str, float]:
        if seq == ["<bos>"]:
            return {"A": 1.4, "B": 1.0}
        if seq == ["<bos>", "A"]:
            return {"bad": 0.0, "worse": -0.1}
        if seq == ["<bos>", "B"]:
            return {"great": 3.0, "ok": 0.0}
        return {"<eos>": 5.0, "tail": -5.0}

    beams = beam_search(["<bos>"], next_fn, beam_width=2, max_tokens=3, stop_tokens=["<eos>"])
    assert beams[0].tokens == ["B", "great"]
    assert beams[0].finished is True
