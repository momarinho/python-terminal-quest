import pytest
from engine import (
    ContextChunk,
    ContextWindowExceededError,
    GenerationConfig,
    MiniTokenizer,
    OfflineMiniLLMEngine,
)


def _make_vocab() -> dict[str, int]:
    words = [
        "<unk>",
        "sys",
        "query",
        "c1",
        "c2",
        "c3",
        "answer",
        "verified",
        "guess",
        "<eos>",
    ]
    return {w: idx for idx, w in enumerate(words)}


def test_engine_orders_context_and_enforces_budget() -> None:
    tok = MiniTokenizer(_make_vocab())
    engine = OfflineMiniLLMEngine(tok, lambda _ids: {"answer": 5.0}, max_context_tokens=10)
    chunks = [
        ContextChunk("c2", "c2", 0.5),
        ContextChunk("c1", "c1", 0.9),
        ContextChunk("c3", "c3", 0.1),
    ]
    prompt, ordered_ids = engine.build_prompt("sys", chunks, "query")
    assert ordered_ids == ["c1", "c3", "c2"]
    assert prompt == "sys\n\nc1\n\nc3\n\nc2\n\nquery"

    with pytest.raises(ContextWindowExceededError):
        engine.generate(
            "sys",
            chunks,
            "query",
            GenerationConfig(max_completion_tokens=6),
        )


def test_engine_greedy_stop_sequence_and_confidence() -> None:
    tok = MiniTokenizer(_make_vocab())
    calls = 0

    def logits_fn(_ids: list[int]) -> dict[str, float]:
        nonlocal calls
        calls += 1
        if calls == 1:
            return {"answer": 4.0, "guess": 0.0}
        if calls == 2:
            return {"verified": 4.0, "guess": 0.0}
        return {"<eos>": 5.0, "guess": 0.0}

    engine = OfflineMiniLLMEngine(tok, logits_fn, max_context_tokens=32, confidence_threshold=0.7)
    res = engine.generate(
        "sys",
        [ContextChunk("c1", "c1", 0.9)],
        "query",
        GenerationConfig(
            max_completion_tokens=5,
            temperature=0.0,
            stop_sequences=("<eos>",),
        ),
    )
    assert res.text == "answer verified"
    assert res.stop_reason == "stop_sequence"
    assert res.completion_tokens == 2
    assert res.confidence == pytest.approx(1.0)
    assert res.low_confidence is False


def test_engine_sampled_low_confidence_flag_and_determinism() -> None:
    tok = MiniTokenizer(_make_vocab())

    def flat_logits(_ids: list[int]) -> dict[str, float]:
        return {"answer": 0.0, "guess": 0.0, "verified": 0.0}

    engine = OfflineMiniLLMEngine(tok, flat_logits, max_context_tokens=32, confidence_threshold=0.6)
    cfg = GenerationConfig(max_completion_tokens=3, temperature=1.0, top_k=3, seed=7)
    r1 = engine.generate("sys", [], "query", cfg)
    r2 = engine.generate("sys", [], "query", cfg)

    assert r1.text == r2.text
    assert r1.stop_reason == "max_tokens"
    assert r1.low_confidence is True
    assert len(r1.telemetry[0].top_alternatives) == 2
