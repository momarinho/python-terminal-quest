import pytest
from forgetting_distill_gate import evaluate_distillation, evaluate_forgetting_gate


def test_forgetting_gate_pass_and_failures() -> None:
    ok = evaluate_forgetting_gate(
        {"mmlu": 0.75, "gsm8k": 0.80, "ifeval": 0.82},
        {"mmlu": 0.74, "gsm8k": 0.81, "ifeval": 0.81},
    )
    assert ok["passed"] is True
    assert ok["reason"] == "ok"
    assert ok["regressed_benchmarks"] == []

    per_bench = evaluate_forgetting_gate(
        {"mmlu": 0.75, "gsm8k": 0.80},
        {"mmlu": 0.70, "gsm8k": 0.81},
        max_drop_per_benchmark=0.02,
        max_avg_drop=0.05,
    )
    assert per_bench["passed"] is False
    assert per_bench["reason"] == "per_benchmark_regression"
    assert per_bench["regressed_benchmarks"] == ["mmlu"]

    avg_fail = evaluate_forgetting_gate(
        {"mmlu": 0.75, "gsm8k": 0.80},
        {"mmlu": 0.732, "gsm8k": 0.782},
        max_drop_per_benchmark=0.02,
        max_avg_drop=0.015,
    )
    assert avg_fail["passed"] is False
    assert avg_fail["reason"] == "avg_regression"

    with pytest.raises(ValueError):
        evaluate_forgetting_gate({"mmlu": 0.7}, {"gsm8k": 0.7})


def test_evaluate_distillation_retention_and_cost() -> None:
    teacher = [
        {"id": "ex-1", "score": 1.0, "cost_usd": 0.04, "latency_ms": 1200.0},
        {"id": "ex-2", "score": 0.8, "cost_usd": 0.04, "latency_ms": 1000.0},
    ]
    student_good = [
        {"id": "ex-2", "score": 0.76, "cost_usd": 0.005, "latency_ms": 200.0},
        {"id": "ex-1", "score": 0.95, "cost_usd": 0.005, "latency_ms": 240.0},
    ]
    res = evaluate_distillation(teacher, student_good)
    assert res["passed"] is True
    assert res["quality_retention"] == pytest.approx(0.95, abs=1e-4)
    assert res["cost_savings_ratio"] == pytest.approx(0.875, abs=1e-4)
    assert res["speedup"] == pytest.approx(5.0, abs=1e-3)
    assert res["rejection_reasons"] == []

    student_bad = [
        {"id": "ex-1", "score": 0.50, "cost_usd": 0.03, "latency_ms": 800.0},
        {"id": "ex-2", "score": 0.50, "cost_usd": 0.03, "latency_ms": 800.0},
    ]
    bad_res = evaluate_distillation(teacher, student_bad)
    assert bad_res["passed"] is False
    assert bad_res["rejection_reasons"] == [
        "quality_below_threshold",
        "insufficient_cost_savings",
    ]
