from barge_in import (
    BargeInConfig,
    BargeInEngine,
    InterruptionEvent,
    PlaybackState,
    WordTiming,
    truncate_to_spoken_offset,
)


def _sample_alignments() -> list[WordTiming]:
    return [
        WordTiming("Your", 0, 180),
        WordTiming("current", 180, 420),
        WordTiming("balance", 420, 750),
        WordTiming("is", 750, 900),
        WordTiming("four", 900, 1150),
        WordTiming("hundred", 1150, 1500),
        WordTiming("dollars.", 1500, 1900),
    ]


def test_noise_and_backchannel_do_not_stop_playback() -> None:
    engine = BargeInEngine(BargeInConfig(min_speech_ms=220, min_confidence=0.65))
    engine.start_assistant_turn(
        "Your current balance is four hundred dollars.",
        _sample_alignments(),
    )

    cough = engine.handle_interruption(
        InterruptionEvent(
            timestamp_ms=300,
            speech_duration_ms=350,
            vad_confidence=0.40,
            partial_transcript="",
            played_ms=300,
        )
    )
    assert cough.action == "IGNORE_NOISE"
    assert cough.stop_playback is False
    assert engine.playback_state == PlaybackState.PLAYING

    backchannel = engine.handle_interruption(
        InterruptionEvent(
            timestamp_ms=500,
            speech_duration_ms=300,
            vad_confidence=0.90,
            partial_transcript="mm-hmm",
            played_ms=500,
        )
    )
    assert backchannel.action == "IGNORE_NOISE"
    assert backchannel.reason == "backchannel_during_playback"
    assert engine.playback_state == PlaybackState.PLAYING


def test_false_interruption_ducks_then_recovers() -> None:
    engine = BargeInEngine(
        BargeInConfig(min_speech_ms=220, min_confidence=0.65, false_interruption_resume_ms=400)
    )
    engine.start_assistant_turn(
        "Your current balance is four hundred dollars.",
        _sample_alignments(),
    )

    suspect = engine.handle_interruption(
        InterruptionEvent(
            timestamp_ms=600,
            speech_duration_ms=120,
            vad_confidence=0.82,
            partial_transcript="",
            played_ms=600,
        )
    )
    assert suspect.action == "DUCK_AND_WAIT"
    assert suspect.playback_state == PlaybackState.PAUSED_SUSPECT
    assert suspect.stop_playback is False

    recovered = engine.check_false_interruption_recovery(silence_since_suspect_ms=450)
    assert recovered.action == "RESUME_PLAYBACK"
    assert recovered.resume_playback is True
    assert recovered.playback_state == PlaybackState.PLAYING
    assert engine.memory[-1].truncated is False


def test_confirmed_barge_in_stops_and_truncates_memory_strictly() -> None:
    alignments = _sample_alignments()
    assert truncate_to_spoken_offset(alignments, 0) == ""
    assert truncate_to_spoken_offset(alignments, 800) == "Your current balance is"

    engine = BargeInEngine()
    engine.start_assistant_turn(
        "Your current balance is four hundred dollars.",
        alignments,
    )

    stop_res = engine.handle_interruption(
        InterruptionEvent(
            timestamp_ms=800,
            speech_duration_ms=310,
            vad_confidence=0.93,
            partial_transcript="wait I already paid",
            played_ms=800,
        )
    )
    assert stop_res.action == "BARGE_IN_STOP"
    assert stop_res.stop_playback is True
    assert stop_res.playback_state == PlaybackState.STOPPED
    assert stop_res.truncated_text == "Your current balance is"
    assert engine.memory[-1].content == "Your current balance is"
    assert engine.memory[-1].truncated is True
    assert engine.memory[-1].spoken_ms == 800
