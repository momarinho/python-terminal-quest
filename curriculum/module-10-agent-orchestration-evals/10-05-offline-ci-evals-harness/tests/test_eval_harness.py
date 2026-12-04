from decimal import Decimal

import pytest
from eval_harness import (
    AgentRunObservation,
    EvalGatePolicy,
    GoldenCase,
    compute_groundedness,
    compute_mrr_at_k,
    compute_pass_at_k,
    compute_pass_power_k,
    compute_recall_at_k,
    compute_trajectory_accuracy,
    evaluate_multi_trial_suite,
    evaluate_suite,
    nearest_rank_percentile,
)


def test_retrieval_groundedness_trajectory_and_percentile_metrics() -> None:
    assert compute_recall_at_k(["d1", "d2"], ["d2", "d3", "d1"], k=2) == 0.5
    assert compute_recall_at_k(["d1", "d2"], ["d2", "d3", "d1"], k=3) == 1.0
    assert compute_mrr_at_k(["d1"], ["d0", "d1", "d2"], k=3) == 0.5
    assert compute_mrr_at_k(["d9"], ["d0", "d1", "d2"], k=3) == 0.0

    snippets = {"doc-1": "Circuit breakers open after five consecutive socket timeouts."}
    assert compute_groundedness(
        "Circuit breakers open after five timeouts.",
        ["doc-1"],
        snippets,
    ) == 1.0
    assert compute_groundedness(
        "Circuit breakers open after five timeouts.",
        ["missing-doc"],
        snippets,
    ) == 0.0
    assert compute_groundedness("Some answer", [], snippets) == 0.0

    assert compute_trajectory_accuracy(["search_docs", "lookup_ticket"], ["search_docs", "lookup_ticket"]) == 1.0
    assert compute_trajectory_accuracy(["search_docs", "lookup_ticket"], ["lookup_ticket", "search_docs"]) == 0.0
    assert compute_trajectory_accuracy(["search_docs", "lookup_ticket"], ["search_docs", "search_docs", "lookup_ticket"]) == 0.0

    assert compute_pass_at_k(5, 2, 3) == 0.9
    assert compute_pass_at_k(4, 0, 2) == 0.0
    assert compute_pass_power_k(5, 4, 3) == 0.512
    assert compute_pass_power_k(4, 4, 3) == 1.0

    assert nearest_rank_percentile([100.0, 200.0, 150.0, 420.0], 95.0) == 420.0
    with pytest.raises(ValueError):
        compute_recall_at_k([], ["d1"], k=1)
    with pytest.raises(ValueError):
        compute_pass_at_k(3, 4, 2)


def test_evaluate_suite_checks_trajectory_and_cost_regression() -> None:
    cases = [
        GoldenCase(
            "c1",
            "How does outbox work?",
            ["d1"],
            "search_docs",
            expected_tool_sequence=["search_docs", "summarize"],
        ),
        GoldenCase(
            "c2",
            "Check billing invoice",
            ["d2"],
            "lookup_invoice",
            expected_tool_sequence=["search_docs", "lookup_invoice"],
        ),
    ]
    good_obs = [
        AgentRunObservation(
            case_id="c1",
            retrieved_doc_ids=["d1", "d9"],
            chosen_tool="search_docs",
            answer_text="Outbox writes domain state and event atomically.",
            cited_doc_ids=["d1"],
            context_snippets={"d1": "Outbox writes domain state and pending event atomically in one transaction."},
            latency_ms=110.0,
            cost_usd=Decimal("0.0020"),
            tool_trajectory=["search_docs", "summarize"],
        ),
        AgentRunObservation(
            case_id="c2",
            retrieved_doc_ids=["d5", "d2"],
            chosen_tool="lookup_invoice",
            answer_text="Billing invoice remains unpaid.",
            cited_doc_ids=["d2"],
            context_snippets={"d2": "Billing invoice status remains unpaid after retry."},
            latency_ms=180.0,
            cost_usd=Decimal("0.0030"),
            tool_trajectory=["search_docs", "lookup_invoice"],
        ),
    ]
    policy = EvalGatePolicy(
        min_recall_at_k=0.9,
        min_mrr_at_k=0.75,
        min_groundedness=0.8,
        min_tool_accuracy=0.9,
        min_trajectory_accuracy=1.0,
        max_p95_latency_ms=250.0,
        max_total_cost_usd=Decimal("0.0100"),
        max_cost_regression_ratio=Decimal("1.20"),
    )

    passing = evaluate_suite(cases, good_obs, policy, k=3, baseline_cost_usd=Decimal("0.0045"))
    assert passing.passed is True
    assert passing.failed_gates == ()
    assert passing.summary.mean_recall_at_k == 1.0
    assert passing.summary.mean_mrr_at_k == 0.75
    assert passing.summary.tool_accuracy == 1.0
    assert passing.summary.trajectory_accuracy == 1.0
    assert passing.summary.total_cost_usd == Decimal("0.0050")

    regressed_obs = [
        good_obs[0],
        AgentRunObservation(
            case_id="c2",
            retrieved_doc_ids=["d5", "d6"],
            chosen_tool="wrong_tool",
            answer_text="Unrelated hallucinated explanation here.",
            cited_doc_ids=["d2"],
            context_snippets={"d2": "Billing invoice status remains unpaid."},
            latency_ms=420.0,
            cost_usd=Decimal("0.0090"),
            tool_trajectory=["lookup_invoice", "search_docs"],
        ),
    ]
    failing = evaluate_suite(cases, regressed_obs, policy, k=2, baseline_cost_usd=Decimal("0.0050"))
    assert failing.passed is False
    assert set(failing.failed_gates) == {
        "recall_at_k",
        "mrr_at_k",
        "groundedness",
        "tool_accuracy",
        "trajectory_accuracy",
        "p95_latency_ms",
        "max_total_cost_usd",
        "cost_regression",
    }


def test_evaluate_multi_trial_suite_separates_pass_at_k_and_pass_power_k() -> None:
    cases = [
        GoldenCase(
            "c1",
            "Outbox pattern",
            ["d1"],
            "search_docs",
            expected_tool_sequence=["search_docs"],
        ),
        GoldenCase(
            "c2",
            "Billing check",
            ["d2"],
            "lookup_invoice",
            expected_tool_sequence=["search_docs", "lookup_invoice"],
        ),
    ]
    ok_c1 = AgentRunObservation(
        case_id="c1",
        retrieved_doc_ids=["d1"],
        chosen_tool="search_docs",
        answer_text="Outbox writes state atomically.",
        cited_doc_ids=["d1"],
        context_snippets={"d1": "Outbox writes state and event atomically."},
        latency_ms=90.0,
        cost_usd=Decimal("0.0010"),
        tool_trajectory=["search_docs"],
    )
    ok_c2 = AgentRunObservation(
        case_id="c2",
        retrieved_doc_ids=["d2"],
        chosen_tool="lookup_invoice",
        answer_text="Invoice remains unpaid.",
        cited_doc_ids=["d2"],
        context_snippets={"d2": "Invoice status remains unpaid."},
        latency_ms=100.0,
        cost_usd=Decimal("0.0010"),
        tool_trajectory=["search_docs", "lookup_invoice"],
    )
    flaky_c2 = AgentRunObservation(
        case_id="c2",
        retrieved_doc_ids=["d2"],
        chosen_tool="lookup_invoice",
        answer_text="Invoice remains unpaid.",
        cited_doc_ids=["d2"],
        context_snippets={"d2": "Invoice status remains unpaid."},
        latency_ms=100.0,
        cost_usd=Decimal("0.0010"),
        tool_trajectory=["lookup_invoice", "search_docs"],  # wrong order
    )

    trial_runs = [
        [ok_c1, ok_c2],
        [ok_c1, flaky_c2],
        [ok_c1, ok_c2],
        [ok_c1, flaky_c2],
    ]
    policy = EvalGatePolicy(
        min_recall_at_k=1.0,
        min_mrr_at_k=1.0,
        min_groundedness=0.8,
        min_tool_accuracy=1.0,
        min_trajectory_accuracy=1.0,
        min_pass_at_k=0.9,
        min_pass_power_k=0.8,
        max_p95_latency_ms=200.0,
        max_total_cost_usd=Decimal("0.0500"),
    )

    report = evaluate_multi_trial_suite(cases, trial_runs, policy, retrieval_k=2, trial_k=3)
    assert report.summary.trials_per_case == 4
    assert report.summary.trial_k == 3
    assert report.summary.mean_pass_at_k == 1.0
    assert report.summary.mean_pass_power_k == 0.5625
    assert report.passed is False
    assert report.failed_gates == ("pass_power_k",)
