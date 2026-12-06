from decimal import Decimal

import pytest
from observability_drift import (
    TelemetryCollector,
    detect_concept_drift,
    detect_data_drift,
)


def test_telemetry_collector_nested_spans_and_error_recording() -> None:
    ticks = iter([100.0, 110.0, 140.0, 150.0, 175.0, 190.0])
    collector = TelemetryCollector(clock_ms=lambda: next(ticks))

    with pytest.raises(RuntimeError), collector.span("orphan"):
        pass

    with collector.trace("tr-1") as tid:
        assert tid == "tr-1"
        with collector.span("agent_turn", kind="agent") as root:
            root.set_attribute("tenant", "acme")
            with collector.span("llm_call", kind="llm") as llm:
                llm.record_usage(
                    prompt_tokens=120,
                    completion_tokens=40,
                    cost_usd=Decimal("0.0012"),
                )
            with pytest.raises(ValueError), collector.span("tool_call", kind="tool") as tool:
                tool.record_usage(
                    prompt_tokens=10,
                    completion_tokens=0,
                    cost_usd=Decimal("0.0001"),
                )
                raise ValueError("bad tool args")

    spans = collector.spans_for_trace("tr-1")
    assert len(spans) == 3
    by_name = {s.name: s for s in spans}
    assert by_name["agent_turn"].parent_span_id is None
    assert by_name["llm_call"].parent_span_id == by_name["agent_turn"].span_id
    assert by_name["tool_call"].parent_span_id == by_name["agent_turn"].span_id
    assert by_name["tool_call"].status == "ERROR"
    assert by_name["tool_call"].error_type == "ValueError"
    assert by_name["agent_turn"].status == "OK"
    assert by_name["llm_call"].status == "OK"
    assert by_name["llm_call"].duration_ms == 30.0

    summary = collector.summarize_trace("tr-1")
    assert summary.span_count == 3
    assert summary.error_count == 1
    assert summary.total_prompt_tokens == 130
    assert summary.total_completion_tokens == 40
    assert summary.total_cost_usd == Decimal("0.0013")
    assert summary.total_latency_ms == 90.0

    with pytest.raises(KeyError):
        collector.summarize_trace("missing-trace")


def test_data_and_concept_drift_detection() -> None:
    baseline = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
    stable = [0.12, 0.22, 0.31, 0.44, 0.52, 0.61, 0.72, 0.81, 0.89, 0.98]
    shifted = [0.85, 0.90, 0.92, 0.95, 0.98, 0.99, 1.0, 0.88, 0.91, 0.96]

    no_drift = detect_data_drift(baseline, stable, num_bins=5, psi_threshold=0.2)
    assert no_drift.drifted is False
    assert no_drift.psi < 0.2

    yes_drift = detect_data_drift(baseline, shifted, num_bins=5, psi_threshold=0.2)
    assert yes_drift.drifted is True
    assert yes_drift.psi >= 0.2

    assert detect_concept_drift(0.95, 0.92, data_drifted=False).diagnosis == "healthy"
    assert detect_concept_drift(0.95, 0.92, data_drifted=True).diagnosis == "data_drift_only"
    assert detect_concept_drift(0.95, 0.78, data_drifted=False).diagnosis == "concept_drift"
    both = detect_concept_drift(0.95, 0.78, data_drifted=True)
    assert both.drifted is True
    assert both.accuracy_drop == 0.17
    assert both.diagnosis == "data_and_concept_drift"

    with pytest.raises(ValueError):
        detect_data_drift([], stable)
    with pytest.raises(ValueError):
        detect_concept_drift(1.2, 0.9, data_drifted=False)
