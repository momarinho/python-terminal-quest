import pytest
from pipeline import ChurnDiagnosticsReport, ChurnMetrics, diagnose_fit, run_churn_diagnostics


def _synthetic_churn_dataset() -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    for i in range(60):
        is_churn = 1 if i < 20 else 0
        records.append(
            {
                "account_id": f"acct-{i}",
                "tenure_months": (2 + (i % 5)) if is_churn else (24 + (i % 12)),
                "support_tickets": (7 + (i % 4)) if is_churn else (1 + (i % 2)),
                "plan": "starter" if is_churn else ("enterprise" if i % 2 == 0 else "pro"),
                "churn": is_churn,
            }
        )
    return records


def test_diagnose_fit_rules() -> None:
    assert diagnose_fit(0.55, 0.52) == "UNDERFITTING"
    assert diagnose_fit(0.95, 0.72) == "OVERFITTING"
    assert diagnose_fit(0.88, 0.84) == "HEALTHY"


def test_run_churn_diagnostics_end_to_end() -> None:
    records = _synthetic_churn_dataset()
    report = run_churn_diagnostics(
        records,
        numeric_keys=["tenure_months", "support_tickets"],
        categorical_keys=["plan"],
        seed=42,
        lr=0.3,
        epochs=50,
    )
    assert isinstance(report, ChurnDiagnosticsReport)
    assert report.split_sizes == {"train": 36, "val": 12, "test": 12}
    assert report.feature_names == [
        "num:tenure_months",
        "num:support_tickets",
        "cat:plan=enterprise",
        "cat:plan=pro",
        "cat:plan=starter",
    ]
    assert len(report.train_losses) == 50
    assert report.train_losses[-1] < report.train_losses[0]
    assert isinstance(report.train_metrics, ChurnMetrics)
    assert isinstance(report.val_metrics, ChurnMetrics)
    assert isinstance(report.test_metrics, ChurnMetrics)
    assert report.test_metrics.f1 >= 0.85
    assert report.fit_diagnosis == "HEALTHY"


def test_run_churn_diagnostics_respects_recall_floor_and_errors() -> None:
    records = _synthetic_churn_dataset()
    report = run_churn_diagnostics(
        records,
        numeric_keys=["tenure_months", "support_tickets"],
        categorical_keys=["plan"],
        min_recall=0.95,
    )
    assert report.val_metrics.recall >= 0.95

    with pytest.raises(ValueError):
        run_churn_diagnostics([], numeric_keys=["tenure_months"], categorical_keys=[])
    with pytest.raises(ValueError):
        run_churn_diagnostics(
            records,
            numeric_keys=["tenure_months"],
            categorical_keys=[],
            min_recall=1.0,
            min_precision=1.0,
            thresholds=(0.9999,),
        )
    with pytest.raises(KeyError):
        run_churn_diagnostics(
            [{"tenure_months": 10}],
            numeric_keys=["tenure_months"],
            categorical_keys=[],
        )
