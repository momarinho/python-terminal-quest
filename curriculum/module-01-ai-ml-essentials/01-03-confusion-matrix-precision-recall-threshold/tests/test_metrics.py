import pytest
from metrics import (
    ClassificationMetrics,
    ConfusionMatrix,
    ThresholdResult,
    compute_confusion_matrix,
    compute_metrics,
    predict_at_threshold,
    tune_threshold,
)


def test_confusion_matrix_and_metrics_basic() -> None:
    y_true = [1, 1, 0, 0, 0, 1, 0, 0]
    y_pred = [1, 0, 1, 0, 0, 1, 0, 0]
    cm = compute_confusion_matrix(y_true, y_pred)
    assert cm == ConfusionMatrix(tp=2, fp=1, tn=4, fn=1)

    m = compute_metrics(y_true, y_pred)
    assert isinstance(m, ClassificationMetrics)
    assert m.accuracy == pytest.approx(6 / 8)
    assert m.precision == pytest.approx(2 / 3)
    assert m.recall == pytest.approx(2 / 3)
    assert m.f1 == pytest.approx(2 / 3)


def test_zero_division_safety_when_no_positives_predicted() -> None:
    y_true = [1, 0, 1, 0]
    y_pred = [0, 0, 0, 0]
    m = compute_metrics(y_true, y_pred)
    assert m.confusion == ConfusionMatrix(tp=0, fp=0, tn=2, fn=2)
    assert m.precision == 0.0
    assert m.recall == 0.0
    assert m.f1 == 0.0


def test_validation_errors() -> None:
    with pytest.raises(ValueError):
        compute_confusion_matrix([], [])
    with pytest.raises(ValueError):
        compute_confusion_matrix([1, 0], [1])
    with pytest.raises(ValueError):
        compute_confusion_matrix([True, False], [1, 0])
    with pytest.raises(ValueError):
        predict_at_threshold([], 0.5)
    with pytest.raises(ValueError):
        predict_at_threshold([0.4, 0.8], 1.2)


def test_tune_threshold_respects_constraints_and_tie_breaks() -> None:
    y_true = [1, 1, 1, 0, 0, 0, 0, 0]
    y_scores = [0.9, 0.7, 0.45, 0.6, 0.3, 0.2, 0.1, 0.05]

    # Without constraints: 0.7 gives tp=2, fp=0 -> prec=1.0, rec=2/3, f1=0.8
    # 0.45 gives tp=3, fp=1 -> prec=0.75, rec=1.0, f1=0.8571
    best = tune_threshold(y_true, y_scores, [0.3, 0.45, 0.7, 0.9])
    assert isinstance(best, ThresholdResult)
    assert best.threshold == pytest.approx(0.45)
    assert best.metrics.f1 == pytest.approx(6 / 7)

    # With min_precision=0.9, 0.45 (prec=0.75) is excluded, so 0.7 wins
    strict_prec = tune_threshold(
        y_true, y_scores, [0.3, 0.45, 0.7, 0.9], min_precision=0.9
    )
    assert strict_prec.threshold == pytest.approx(0.7)

    # Impossible constraint raises ValueError
    with pytest.raises(ValueError):
        tune_threshold(
            y_true, y_scores, [0.3, 0.45, 0.7], min_precision=0.95, min_recall=0.95
        )
