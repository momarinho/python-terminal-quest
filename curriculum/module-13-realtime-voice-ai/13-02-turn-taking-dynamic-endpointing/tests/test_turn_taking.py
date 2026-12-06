from turn_taking import (
    AudioFrame,
    EndpointConfig,
    EndpointMode,
    TurnState,
    TurnTakingEngine,
    classify_incomplete_pause,
    is_backchannel,
)


def test_backchannel_filtering_ignores_mm_hmm_and_yeah() -> None:
    cfg = EndpointConfig(base_silence_ms=500)
    assert is_backchannel("mm-hmm.", cfg) is True
    assert is_backchannel("Yeah, okay!", cfg) is True
    assert is_backchannel("Yes, cancel my plan", cfg) is False

    engine = TurnTakingEngine(config=cfg, mode=EndpointMode.SEMANTIC_HYBRID)
    d1 = engine.process_frame(AudioFrame(timestamp_ms=100, vad_speech=True, transcript="mm-hmm"))
    assert d1.state == TurnState.SPEAKING
    assert d1.action == "CONTINUE_LISTENING"

    d2 = engine.process_frame(AudioFrame(timestamp_ms=650, vad_speech=False, eot_prob=0.95))
    assert d2.action == "IGNORE_BACKCHANNEL"
    assert d2.reason == "backchannel_filtered"
    assert d2.committed_transcript is None
    assert d2.state == TurnState.LISTENING


def test_semantic_hybrid_fast_commit_vs_silence_only() -> None:
    hybrid = TurnTakingEngine(mode=EndpointMode.SEMANTIC_HYBRID)
    silence_only = TurnTakingEngine(mode=EndpointMode.SILENCE_ONLY)

    speech = AudioFrame(timestamp_ms=1000, vad_speech=True, transcript="Yes, cancel my subscription.")
    hybrid.process_frame(speech)
    silence_only.process_frame(speech)

    probe = AudioFrame(timestamp_ms=1250, vad_speech=False, eot_prob=0.90)
    d_hybrid = hybrid.process_frame(probe)
    d_silence = silence_only.process_frame(probe)

    assert d_hybrid.action == "COMMIT_TURN"
    assert d_hybrid.committed_transcript == "Yes, cancel my subscription."
    assert d_hybrid.effective_timeout_ms == 220

    assert d_silence.action == "WAIT_LONGER"
    assert d_silence.effective_timeout_ms == 500


def test_incomplete_phone_and_thinking_pause_extend_timeout() -> None:
    assert classify_incomplete_pause("My number is 415-555") == "incomplete_entity"
    assert classify_incomplete_pause("Email is alex@") == "incomplete_entity"
    assert classify_incomplete_pause("Let me check, um") == "thinking_pause"
    assert classify_incomplete_pause("My number is 415-555-0199") is None

    engine = TurnTakingEngine(mode=EndpointMode.SEMANTIC_HYBRID)
    engine.process_frame(AudioFrame(timestamp_ms=0, vad_speech=True, transcript="My number is 415-555"))

    # Even with high eot_prob at 900ms, incomplete phone must NOT commit yet
    d_wait = engine.process_frame(AudioFrame(timestamp_ms=900, vad_speech=False, eot_prob=0.95))
    assert d_wait.state == TurnState.THINKING_PAUSE
    assert d_wait.action == "WAIT_LONGER"
    assert d_wait.reason == "incomplete_entity"
    assert d_wait.effective_timeout_ms == 1600

    # User finishes phone number -> commits cleanly
    engine.process_frame(AudioFrame(timestamp_ms=1100, vad_speech=True, transcript="My number is 415-555-0199"))
    d_done = engine.process_frame(AudioFrame(timestamp_ms=1350, vad_speech=False, eot_prob=0.90))
    assert d_done.action == "COMMIT_TURN"
    assert d_done.committed_transcript == "My number is 415-555-0199"
