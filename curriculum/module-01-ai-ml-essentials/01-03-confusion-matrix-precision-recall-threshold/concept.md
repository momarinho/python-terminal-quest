# Confusion Matrix, Precision/Recall/F1 & Threshold Tuning

Accuracy is misleading on imbalanced customer datasets. If only 2% of transactions are fraudulent or 5% of accounts churn, a trivial model that always predicts `0` achieves 95%–98% accuracy while missing every single positive case.

## Binary Classification Metrics

Given binary ground-truth labels (`0` or `1`) and predicted labels (`0` or `1`):
- **Confusion Matrix**:
  - `tp` (True Positives): `y_true == 1` and `y_pred == 1`
  - `fp` (False Positives): `y_true == 0` and `y_pred == 1`
  - `tn` (True Negatives): `y_true == 0` and `y_pred == 0`
  - `fn` (False Negatives): `y_true == 1` and `y_pred == 0`
- **Accuracy**: `(tp + tn) / (tp + fp + tn + fn)`
- **Precision**: `tp / (tp + fp)` (or `0.0` when `tp + fp == 0`) — "Of the alerts we raised, how many were real?"
- **Recall**: `tp / (tp + fn)` (or `0.0` when `tp + fn == 0`) — "Of all real positives, how many did we catch?"
- **F1 Score**: `2 * precision * recall / (precision + recall)` (or `0.0` when `precision + recall == 0`) — harmonic mean balancing precision and recall.

## Decision Threshold Tuning

Classifiers output continuous probabilities `y_scores` in `[0.0, 1.0]`. Changing the decision threshold (`score >= threshold -> 1 else 0`) trades precision against recall without retraining the model. Customer engagements often impose a **business SLA constraint**—for example, catching at least 80% of churners (`min_recall=0.80`) or keeping false-alarm alert precision above 50% (`min_precision=0.50`).

## Public Contract (`metrics.py`)

- `ConfusionMatrix(tp, fp, tn, fn)`: `@dataclass(frozen=True, slots=True)`.
- `ClassificationMetrics(confusion, accuracy, precision, recall, f1)`: `@dataclass(frozen=True, slots=True)`.
- `ThresholdResult(threshold, metrics)`: `@dataclass(frozen=True, slots=True)`.
- `compute_confusion_matrix(y_true, y_pred) -> ConfusionMatrix`: raises `ValueError` on empty inputs, mismatched lengths, or non-binary values (including `bool`).
- `compute_metrics(y_true, y_pred) -> ClassificationMetrics`: zero-safe precision, recall, and F1.
- `predict_at_threshold(y_scores, threshold=0.5) -> list[int]`: predicts `1` if `score >= threshold` else `0`; raises `ValueError` if `y_scores` is empty or `threshold` is outside `[0.0, 1.0]`.
- `tune_threshold(y_true, y_scores, thresholds, *, min_precision=None, min_recall=None) -> ThresholdResult`:
  - Raises `ValueError` on empty inputs, mismatched lengths, invalid thresholds outside `[0.0, 1.0]`, or when no threshold satisfies the constraints.
  - Among valid thresholds, picks the one with highest `f1`, breaking ties by highest `recall`, then highest `threshold`.
