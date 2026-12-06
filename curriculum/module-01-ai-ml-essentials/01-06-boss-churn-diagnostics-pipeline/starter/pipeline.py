from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class ChurnMetrics:
    """Binary classification metrics for a single split."""

    tp: int
    fp: int
    tn: int
    fn: int
    accuracy: float
    precision: float
    recall: float
    f1: float


@dataclass(frozen=True, slots=True)
class ChurnDiagnosticsReport:
    """End-to-end churn baseline diagnostics output."""

    split_sizes: dict[str, int]
    feature_names: list[str]
    chosen_threshold: float
    train_metrics: ChurnMetrics
    val_metrics: ChurnMetrics
    test_metrics: ChurnMetrics
    fit_diagnosis: str
    train_losses: list[float]


def diagnose_fit(
    train_f1: float,
    val_f1: float,
    *,
    underfit_threshold: float = 0.65,
    overfit_gap: float = 0.15,
) -> str:
    """Classify learning curve health as 'UNDERFITTING', 'OVERFITTING', or 'HEALTHY'.

    Rules:
    - 'UNDERFITTING' if train_f1 < underfit_threshold and val_f1 < underfit_threshold.
    - 'OVERFITTING' if (train_f1 - val_f1) >= overfit_gap.
    - 'HEALTHY' otherwise.
    """
    raise NotImplementedError("Implement diagnose_fit")


def run_churn_diagnostics(
    records: Sequence[Mapping[str, Any]],
    *,
    numeric_keys: Sequence[str],
    categorical_keys: Sequence[str],
    label_key: str = "churn",
    val_ratio: float = 0.2,
    test_ratio: float = 0.2,
    seed: int = 42,
    lr: float = 0.2,
    epochs: int = 40,
    thresholds: Sequence[float] = (0.3, 0.4, 0.5, 0.6, 0.7),
    min_recall: float | None = None,
    min_precision: float | None = None,
) -> ChurnDiagnosticsReport:
    """Run leak-free stratified split, encoding, logistic regression, threshold tuning, and diagnostics.

    Contract:
    - Raises ValueError if records or thresholds are empty, ratios are invalid
      (val_ratio < 0, test_ratio < 0, val_ratio + test_ratio >= 1.0), lr <= 0,
      epochs < 1, or no threshold satisfies min_recall / min_precision.
    - Raises KeyError if any record lacks label_key.
    - Fits numeric (mean, population std; std=1.0 if 0) and sorted categorical
      vocabularies strictly on train; unseen categories map to all-0.0.
    - Trains logistic regression (sigmoid(w . x + b)) for `epochs` steps, recording
      pre-update binary cross-entropy loss per epoch in `train_losses`.
    - Tunes `chosen_threshold` on `val` scores only, then evaluates train/val/test
      metrics at `chosen_threshold`.
    - `split_sizes` has keys {'train', 'val', 'test'}.
    - `feature_names` has ['num:<k>', ..., 'cat:<k>=<cat>', ...].
    """
    raise NotImplementedError("Implement run_churn_diagnostics")
