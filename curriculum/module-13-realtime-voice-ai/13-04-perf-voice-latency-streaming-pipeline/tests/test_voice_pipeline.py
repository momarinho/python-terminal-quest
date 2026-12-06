from voice_pipeline import (
    LatencyBudget,
    SentenceChunker,
    StreamingVoicePipeline,
    TurnSpec,
)


def test_sentence_chunker_emits_on_boundaries_with_min_length() -> None:
    chunker = SentenceChunker(min_chunk_chars=12)
    assert chunker.push_token("Dr.") == []
    assert chunker.push_token(" Smith is ready.") == ["Dr. Smith is ready."]
    assert chunker.push_token(" Please hold") == []
    assert chunker.flush() == "Please hold"
    assert chunker.flush() is None


def test_speculative_hit_cuts_ttfa_under_budget() -> None:
    pipeline = StreamingVoicePipeline(LatencyBudget(max_ttfa_ms=800))
    metrics = pipeline.run_turn(
        TurnSpec(
            asr_final_ms=240,
            llm_ttft_ms=450,
            tts_ttfb_ms=180,
            final_transcript="Check my order status",
            speculative_transcript="  check my order status ",
            llm_tokens=["Your order ", "is shipped. ", "It arrives ", "tomorrow!"],
        )
    )
    assert metrics.speculative_hit is True
    assert metrics.used_filler is False
    assert metrics.ttfa_ms == 420
    assert metrics.within_budget is True
    assert metrics.tts_chunks == ["Your order is shipped.", "It arrives tomorrow!"]


def test_slow_tool_call_triggers_filler_and_preserves_ttfa_budget() -> None:
    pipeline = StreamingVoicePipeline(LatencyBudget(max_ttfa_ms=800, filler_threshold_ms=350))
    metrics = pipeline.run_turn(
        TurnSpec(
            asr_final_ms=250,
            llm_ttft_ms=320,
            tts_ttfb_ms=190,
            tool_latency_ms=1400,
            final_transcript="What is my refund status?",
            speculative_transcript="What is my order status?",
            llm_tokens=["Your refund ", "was processed ", "this morning."],
        )
    )
    assert metrics.speculative_hit is False
    assert metrics.used_filler is True
    assert metrics.ttfa_ms == 440
    assert metrics.within_budget is True
    assert metrics.tts_chunks == [
        "One moment while I check that for you.",
        "Your refund was processed this morning.",
    ]
