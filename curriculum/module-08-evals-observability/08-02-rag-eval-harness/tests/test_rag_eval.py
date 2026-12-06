from decimal import Decimal

import pytest
from rag_eval import (
    RagCase,
    RagGatePolicy,
    RagObservation,
    compute_citation_faithfulness,
    compute_mrr_at_k,
    compute_recall_at_k,
    evaluate_rag_suite,
    nearest_rank_percentile,
)


def test_retrieval_faithfulness_and_percentile_metrics() -> None:
    assert compute_recall_at_k(["d1", "d2", "d1"], ["d2", "d3", "d1"], k=2) == 0.5
    assert compute_recall_at_k(["d1", "d2"], ["d2", "d3", "d1"], k=3) == 1.0
    assert compute_mrr_at_k(["d1"], ["d0", "d1", "d2"], k=3) == 0.5
    assert compute_mrr_at_k(["d9"], ["d0", "d1", "d2"], k=3) == 0.0

    snippets = {"doc-1": "Circuit breakers open after five consecutive socket timeouts."}
    assert (
        compute_citation_faithfulness(
            "Circuit breakers open after five timeouts.",
            ["doc-1"],
            snippets,
        )
        == 1.0
    )
    assert (
        compute_citation_faithfulness(
            "Circuit breakers open after five timeouts.",
            ["missing-doc"],
            snippets,
        )
        == 0.0
    )
    assert compute_citation_faithfulness("Some answer", [], snippets) == 0.0
    assert compute_citation_faithfulness("the and for", ["doc-1"], snippets) == 0.0

    assert nearest_rank_percentile([100.0, 200.0, 150.0, 420.0], 95.0) == 420.0
    with pytest.raises(ValueError):
        compute_recall_at_k([], ["d1"], k=1)
    with pytest.raises(ValueError):
        compute_mrr_at_k(["d1"], ["d1"], k=0)
    with pytest.raises(ValueError):
        nearest_rank_percentile([], 95.0)
    with pytest.raises(ValueError):
        nearest_rank_percentile([1.0], 0.0)


def test_evaluate_rag_suite_passes_and_catches_regressions() -> None:
    cases = [
        RagCase("c1", "How does outbox work?", ["d1"]),
        RagCase("c2", "Check billing invoice policy", ["d2"]),
    ]
    good_obs = [
        RagObservation(
            case_id="c1",
            retrieved_doc_ids=["d1", "d9"],
            answer_text="Outbox writes domain state and event atomically.",
            cited_doc_ids=["d1"],
            context_snippets={"d1": "Outbox writes domain state and pending event atomically."},
            latency_ms=110.0,
            cost_usd=Decimal("0.0020"),
        ),
        RagObservation(
            case_id="c2",
            retrieved_doc_ids=["d5", "d2"],
            answer_text="Billing invoice remains unpaid.",
            cited_doc_ids=["d2"],
            context_snippets={"d2": "Billing invoice status remains unpaid after retry."},
            latency_ms=180.0,
            cost_usd=Decimal("0.0030"),
        ),
    ]
    policy = RagGatePolicy(
        min_recall_at_k=0.9,
        min_mrr_at_k=0.75,
        min_faithfulness=0.8,
        max_p95_latency_ms=250.0,
        max_total_cost_usd=Decimal("0.0100"),
        max_cost_regression_ratio=Decimal("1.20"),
    )

    passing = evaluate_rag_suite(cases, good_obs, policy, k=3, baseline_cost_usd=Decimal("0.0045"))
    assert passing.passed is True
    assert passing.failed_gates == ()
    assert passing.summary.mean_recall_at_k == 1.0
    assert passing.summary.mean_mrr_at_k == 0.75
    assert passing.summary.mean_faithfulness == 1.0
    assert passing.summary.p95_latency_ms == 180.0
    assert passing.summary.total_cost_usd == Decimal("0.0050")

    regressed_obs = [
        good_obs[0],
        RagObservation(
            case_id="c2",
            retrieved_doc_ids=["d5", "d6"],
            answer_text="Fabricated unsupported claim here.",
            cited_doc_ids=["hallucinated-doc"],
            context_snippets={"d2": "Billing invoice status remains unpaid after retry."},
            latency_ms=340.0,
            cost_usd=Decimal("0.0110"),
        ),
    ]
    failing = evaluate_rag_suite(
        cases, regressed_obs, policy, k=3, baseline_cost_usd=Decimal("0.0050")
    )
    assert failing.passed is False
    assert set(failing.failed_gates) == {
        "recall_at_k",
        "mrr_at_k",
        "faithfulness",
        "p95_latency_ms",
        "max_total_cost_usd",
        "cost_regression",
    }


def test_evaluate_rag_suite_alignment_errors() -> None:
    policy = RagGatePolicy(
        min_recall_at_k=0.5,
        min_mrr_at_k=0.5,
        min_faithfulness=0.5,
        max_p95_latency_ms=500.0,
        max_total_cost_usd=Decimal("1.0"),
    )
    case = RagCase("c1", "q", ["d1"])
    obs = RagObservation("c1", ["d1"], "ok", ["d1"], {"d1": "ok"}, 10.0, Decimal("0.001"))

    with pytest.raises(ValueError):
        evaluate_rag_suite([], [], policy)
    with pytest.raises(ValueError):
        evaluate_rag_suite([case], [], policy)
    with pytest.raises(ValueError):
        evaluate_rag_suite([case, RagCase("c2", "q2", ["d2"])], [obs, obs], policy)
    with pytest.raises(ValueError):
        evaluate_rag_suite(
            [case],
            [RagObservation("other", ["d1"], "ok", ["d1"], {"d1": "ok"}, 10.0, Decimal("0.001"))],
            policy,
        )
