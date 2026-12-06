from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ConfusionMatrix:
    """Binary classification confusion counts."""

    tp: int
    fp: int
    tn: int
    fn: int


@dataclass(frozen=True, slots=True)
class ClassificationMetrics:
    """Summary binary classification metrics."""

    confusion: ConfusionMatrix
    accuracy: float
    precision: float
    recall: float
    f1: float


@dataclass(frozen=True, slots=True)
class ThresholdResult:
    """Selected probability threshold and its resulting metrics."""

    threshold: float
    metrics: ClassificationMetrics


def _validate_binary_pair(y_true: Sequence[int], y_pred: Sequence[int]) -> None:
    if not y_true or not y_pred:
        raise ValueError("y_true and y_pred must not be empty")
    if len(y_true) != len(y_pred):
        raise ValueError("y_true and y_pred must have the same length")
    for val in (*y_true, *y_pred):
        if isinstance(val, bool) or val not in (0, 1):
            raise ValueError(f"Labels must be 0 or 1, got {val!r}")


def compute_confusion_matrix(
    y_true: Sequence[int],
    y_pred: Sequence[int],
) -> ConfusionMatrix:
    """Compute TP, FP, TN, FN for binary 0/1 sequences."""
    _validate_binary_pair(y_true, y_pred)
    tp = fp = tn = fn = 0
    for yt, yp in zip(y_true, y_pred, strict=True):
        if yt == 1 and yp == 1:
            tp += 1
        elif yt == 0 and yp == 1:
            fp += 1
        elif yt == 0 and yp == 0:
            tn += 1
        else:
            fn += 1
    return ConfusionMatrix(tp=tp, fp=fp, tn=tn, fn=fn)


def compute_metrics(
    y_true: Sequence[int],
    y_pred: Sequence[int],
) -> ClassificationMetrics:
    """Compute accuracy, precision, recall, and F1 with zero-division safety (0.0)."""
    cm = compute_confusion_matrix(y_true, y_pred)
    total = cm.tp + cm.fp + cm.tn + cm.fn
    accuracy = (cm.tp + cm.tn) / total
    precision = cm.tp / (cm.tp + cm.fp) if (cm.tp + cm.fp) > 0 else 0.0
    recall = cm.tp / (cm.tp + cm.fn) if (cm.tp + cm.fn) > 0 else 0.0
    f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    return ClassificationMetrics(
        confusion=cm,
        accuracy=accuracy,
        precision=precision,
        recall=recall,
        f1=f1,
    )


def predict_at_threshold(
    y_scores: Sequence[float],
    threshold: float = 0.5,
) -> list[int]:
    """Convert probability scores to binary 0/1 predictions (score >= threshold -> 1)."""
    if not y_scores:
        raise ValueError("y_scores must not be empty")
    if not (0.0 <= threshold <= 1.0):
        raise ValueError("threshold must be between 0.0 and 1.0")
    return [1 if score >= threshold else 0 for score in y_scores]


def tune_threshold(
    y_true: Sequence[int],
    y_scores: Sequence[float],
    thresholds: Sequence[float],
    *,
    min_precision: float | None = None,
    min_recall: float | None = None,
) -> ThresholdResult:
    """Select the best threshold maximizing F1 subject to optional precision/recall floors."""
    if not y_true or not y_scores or not thresholds:
        raise ValueError("y_true, y_scores, and thresholds must not be empty")
    if len(y_true) != len(y_scores):
        raise ValueError("y_true and y_scores must have the same length")

    candidates: list[ThresholdResult] = []
    for t in thresholds:
        preds = predict_at_threshold(y_scores, threshold=t)
        m = compute_metrics(y_true, preds)
        if min_precision is not None and m.precision < min_precision:
            continue
        if min_recall is not None and m.recall < min_recall:
            continue
        candidates.append(ThresholdResult(threshold=float(t), metrics=m))

    if not candidates:
        raise ValueError("No threshold satisfies the precision/recall constraints")

    return max(
        candidates,
        key=lambda c: (c.metrics.f1, c.metrics.recall, c.threshold),
    )
