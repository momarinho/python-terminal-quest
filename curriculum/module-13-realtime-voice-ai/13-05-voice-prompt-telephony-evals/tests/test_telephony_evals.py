from decimal import Decimal

from telephony_evals import (
    CallerScenario,
    CostRateCard,
    TelephonyController,
    apply_pronunciation_dict,
    build_asr_keyterms,
    calculate_cost_per_minute_usd,
    estimate_call_cost_usd,
    format_date_for_tts,
    format_digits_for_tts,
    run_caller_evals,
)


def test_voice_prompt_formatting_and_keyterms() -> None:
    spoken = apply_pronunciation_dict(
        "Welcome to PyQuest API support.",
        {"PyQuest": "Pie Quest", "API": "A P I"},
    )
    assert spoken == "Welcome to Pie Quest A P I support."
    assert format_digits_for_tts("409-2") == "four zero nine two"
    assert format_date_for_tts("2026-03-05") == "March 5, 2026"

    keyterms = build_asr_keyterms(["PyQuest", "pyquest", "  SIP Trunk ", ""], boost=2.5)
    assert keyterms == [
        {"term": "PyQuest", "boost": 2.5},
        {"term": "SIP Trunk", "boost": 2.5},
    ]


def test_telephony_controller_amd_dtmf_language_and_warm_transfer() -> None:
    ctrl = TelephonyController(default_language="en")
    assert ctrl.detect_language_switch("Can we speak in español please?") == "es"

    amd_machine = ctrl.route_telephony_event("AMD_RESULT", {"machine": True, "leave_voicemail": False})
    assert amd_machine.action == "HANGUP_VOICEMAIL"

    assert ctrl.route_telephony_event("DTMF_DIGIT", {"digit": "4", "expected_length": 4}).action == "DTMF_COLLECTING"
    assert ctrl.route_telephony_event("DTMF_DIGIT", {"digit": "1", "expected_length": 4}).action == "DTMF_COLLECTING"
    done = ctrl.route_telephony_event("DTMF_DIGIT", {"digit": "#", "expected_length": 4})
    assert done.action == "DTMF_COMPLETE"
    assert done.dtmf_buffer == "41"

    handoff = ctrl.route_telephony_event(
        "WARM_TRANSFER",
        {"caller_name": "Ana", "intent": "billing_dispute", "verified": True, "queue": "billing_l2"},
    )
    assert handoff.action == "WARM_TRANSFER"
    assert handoff.target == "billing_l2"
    assert "caller=Ana" in handoff.summary
    assert "verified=True" in handoff.summary


def test_cost_per_minute_and_caller_eval_runner() -> None:
    rates = CostRateCard(
        telephony_per_min=Decimal("0.0130"),
        asr_per_min=Decimal("0.0043"),
        llm_per_min=Decimal("0.0185"),
        tts_per_min=Decimal("0.0150"),
    )
    assert calculate_cost_per_minute_usd(rates) == Decimal("0.0508")
    assert estimate_call_cost_usd(90, rates) == Decimal("0.0762")

    scenarios = [
        CallerScenario("sc-1", ["Hola, español por favor"], "es", "CONTINUE_HUMAN", 700),
        CallerScenario("sc-2", ["Transfer me to a human"], "en", "WARM_TRANSFER", 600),
    ]

    def sim(sc: CallerScenario) -> tuple[str, str, int]:
        if sc.scenario_id == "sc-1":
            return ("es", "CONTINUE_HUMAN", 520)
        return ("en", "WARM_TRANSFER", 750)

    summary = run_caller_evals(scenarios, sim)
    assert summary.total == 2
    assert summary.passed == 1
    assert summary.failed == 1
    assert summary.pass_rate == 0.5
    assert summary.results[1].passed is False
    assert "latency=750>600" in summary.results[1].reason
