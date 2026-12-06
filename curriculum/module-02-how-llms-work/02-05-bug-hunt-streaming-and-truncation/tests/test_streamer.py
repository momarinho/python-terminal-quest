import pytest
from streamer import (
    select_token,
    stream_tokens,
    truncate_context_preserving_edges,
)


def test_select_token_handles_zero_temperature_and_ties() -> None:
    assert select_token({"b": 2.0, "a": 2.0, "c": 1.0}, temperature=0.0) == "a"
    assert select_token({"x": 3.0, "y": 1.0}, temperature=0.5) == "x"
    with pytest.raises(ValueError):
        select_token({}, temperature=0.0)
    with pytest.raises(ValueError):
        select_token({"a": 1.0}, temperature=-0.1)


def test_stream_tokens_partial_stop_match_and_eof_flush() -> None:
    emitted = "".join(
        stream_tokens(
            ["Hello", " <", "|end", "|>", " trailing"],
            stop_sequences=["<|end|>"],
        )
    )
    assert emitted == "Hello "

    flushed = "".join(
        stream_tokens(
            ["Hello", " <world"],
            stop_sequences=["<|end|>"],
        )
    )
    assert flushed == "Hello <world"


def test_truncate_context_preserving_edges_drops_middle_first() -> None:
    prompt = truncate_context_preserving_edges(
        system_prompt="SYS: follow rules.",
        context_blocks=[
            "B1 edge start",
            "B2 middle drop",
            "B3 middle drop",
            "B4 edge end",
        ],
        user_query="Q: summarize?",
        max_tokens=11,
    )
    assert prompt.startswith("SYS: follow rules.")
    assert prompt.endswith("Q: summarize?")
    assert "B1 edge start" in prompt
    assert "B4 edge end" in prompt
    assert "B2 middle drop" not in prompt
    assert "B3 middle drop" not in prompt


def test_truncate_raises_when_edges_exceed_budget() -> None:
    with pytest.raises(ValueError):
        truncate_context_preserving_edges(
            system_prompt="one two three",
            context_blocks=[],
            user_query="four five",
            max_tokens=4,
        )
