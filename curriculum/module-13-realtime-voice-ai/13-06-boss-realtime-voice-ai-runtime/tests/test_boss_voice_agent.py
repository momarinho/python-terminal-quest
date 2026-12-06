from decimal import Decimal

from audio_duplex import ConversationMessage
from voice_agent import (
    BossEvalCase,
    CallerEvent,
    VoiceAgentRuntime,
    VoiceRuntimeConfig,
    run_boss_eval_suite,
)


def _mock_llm(text: str, lang: str, memory: list[ConversationMessage]) -> list[str]:
    if lang == "es":
        return ["Claro, ", "tu cuenta de PyQuest ", "está verificada."]
    return ["Welcome to PyQuest. ", "Your refund is ", "scheduled for tomorrow."]


def test_boss_full_duplex_barge_in_dtmf_and_warm_transfer() -> None:
    cfg = VoiceRuntimeConfig(
        max_ttfa_ms=800,
        pronunciation_dict={"PyQuest": "Pie Quest"},
    )
    runtime = VoiceAgentRuntime(cfg)

    events = [
        CallerEvent("AMD_RESULT", 0, {"machine": False}),
        CallerEvent("DTMF_DIGIT", 100, {"digit": "4", "expected_length": 4}),
        CallerEvent("DTMF_DIGIT", 200, {"digit": "2", "expected_length": 4}),
        CallerEvent("DTMF_DIGIT", 300, {"digit": "#", "expected_length": 4}),
        # Backchannel ignored
        CallerEvent("USER_AUDIO", 400, {"vad_speech": True, "transcript": "mm-hmm"}),
        CallerEvent("USER_AUDIO", 950, {"vad_speech": False, "eot_prob": 0.9}),
        # Real turn with slow tool -> filler keeps TTFA <= 800ms
        CallerEvent("USER_AUDIO", 1000, {"vad_speech": True, "transcript": "Check my refund"}),
        CallerEvent(
            "USER_AUDIO",
            1250,
            {
                "vad_speech": False,
                "eot_prob": 0.9,
                "asr_final_ms": 220,
                "llm_ttft_ms": 300,
                "tts_ttfb_ms": 180,
                "tool_latency_ms": 1100,
            },
        ),
        # Caller barges in at 350ms played -> truncates assistant memory
        CallerEvent(
            "USER_AUDIO",
            2000,
            {
                "vad_speech": True,
                "transcript": "Transfer me to a human agent",
                "speech_duration_ms": 300,
                "vad_confidence": 0.91,
                "played_ms": 350,
            },
        ),
        CallerEvent("USER_AUDIO", 2250, {"vad_speech": False, "eot_prob": 0.92}),
    ]

    summary = runtime.run_session("sess-1", events, duration_seconds=60, llm_responder=_mock_llm)
    assert summary.final_status == "TRANSFERRED"
    assert summary.verified_dtmf == "42"
    assert summary.all_within_ttfa_budget is True
    assert summary.max_ttfa_ms_observed == 400
    assert summary.truncated_turns == 1
    assert "BARGE_IN_STOP" in summary.actions
    assert "WARM_TRANSFER" in summary.actions
    assert summary.transfer_summary is not None
    assert "verified=True" in summary.transfer_summary
    assert summary.total_cost_usd == Decimal("0.0508")
    assert any("Pie Quest" in chunk for chunk in summary.tts_chunks_emitted)


def test_boss_eval_suite_runs_voicemail_and_spanish_cases() -> None:
    cfg = VoiceRuntimeConfig(max_ttfa_ms=800, pronunciation_dict={"PyQuest": "Pie Quest"})
    cases = [
        BossEvalCase(
            case_id="amd-hangup",
            events=[CallerEvent("AMD_RESULT", 0, {"machine": True, "leave_voicemail": False})],
            duration_seconds=15,
            expected_status="ENDED_VOICEMAIL",
            expected_language="en",
            max_ttfa_ms=800,
        ),
        BossEvalCase(
            case_id="es-speculative",
            events=[
                CallerEvent("USER_AUDIO", 0, {"vad_speech": True, "transcript": "Hola, español por favor"}),
                CallerEvent(
                    "USER_AUDIO",
                    250,
                    {
                        "vad_speech": False,
                        "eot_prob": 0.9,
                        "asr_final_ms": 200,
                        "llm_ttft_ms": 500,
                        "tts_ttfb_ms": 180,
                        "speculative_transcript": "hola, español por favor",
                    },
                ),
            ],
            duration_seconds=30,
            expected_status="COMPLETED",
            expected_language="es",
            max_ttfa_ms=800,
        ),
    ]

    report = run_boss_eval_suite(cases, cfg, _mock_llm)
    assert report["total"] == 2
    assert report["passed"] == 2
    assert report["failed"] == 0
    assert report["pass_rate"] == 1.0
