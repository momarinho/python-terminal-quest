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


def compute_confusion_matrix(
    y_true: Sequence[int],
    y_pred: Sequence[int],
) -> ConfusionMatrix:
    """Compute TP, FP, TN, FN for binary 0/1 sequences.

    Raises ValueError if inputs are empty, have different lengths, or contain
    booleans / values other than 0 or 1.
    """
    raise NotImplementedError("Implement compute_confusion_matrix")


def compute_metrics(
    y_true: Sequence[int],
    y_pred: Sequence[int],
) -> ClassificationMetrics:
    """Compute accuracy, precision, recall, and F1 with zero-division safety (0.0)."""
    raise NotImplementedError("Implement compute_metrics")


def predict_at_threshold(
    y_scores: Sequence[float],
    threshold: float = 0.5,
) -> list[int]:
    """Convert probability scores to binary 0/1 predictions (score >= threshold -> 1).

    Raises ValueError if y_scores is empty or threshold is outside [0.0, 1.0].
    """
    raise NotImplementedError("Implement predict_at_threshold")


def tune_threshold(
    y_true: Sequence[int],
    y_scores: Sequence[float],
    thresholds: Sequence[float],
    *,
    min_precision: float | None = None,
    min_recall: float | None = None,
) -> ThresholdResult:
    """Select the best threshold maximizing F1 subject to optional precision/recall floors.

    Contract:
    - Raises ValueError on empty inputs, mismatched lengths, or thresholds outside [0.0, 1.0].
    - Filters candidates where precision >= min_precision (if given) and recall >= min_recall (if given).
    - Raises ValueError if no candidate satisfies the constraints.
    - Ties are broken by highest recall, then highest threshold.
    """
    raise NotImplementedError("Implement tune_threshold")
