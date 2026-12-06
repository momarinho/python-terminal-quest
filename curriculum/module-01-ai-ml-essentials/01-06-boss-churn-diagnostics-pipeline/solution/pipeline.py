from __future__ import annotations

import math
import random
from collections import defaultdict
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


def _sigmoid(x: float) -> float:
    if x >= 0.0:
        return 1.0 / (1.0 + math.exp(-x))
    z = math.exp(x)
    return z / (1.0 + z)


def _compute_metrics(y_true: Sequence[int], y_pred: Sequence[int]) -> ChurnMetrics:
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
    total = tp + fp + tn + fn
    accuracy = (tp + tn) / total if total > 0 else 0.0
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    return ChurnMetrics(
        tp=tp,
        fp=fp,
        tn=tn,
        fn=fn,
        accuracy=accuracy,
        precision=precision,
        recall=recall,
        f1=f1,
    )


def _stratified_split(
    records: Sequence[Mapping[str, Any]],
    *,
    label_key: str,
    val_ratio: float,
    test_ratio: float,
    seed: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    buckets: dict[Any, list[dict[str, Any]]] = defaultdict(list)
    for rec in records:
        if label_key not in rec:
            raise KeyError(label_key)
        buckets[rec[label_key]].append(dict(rec))

    rng = random.Random(seed)
    train: list[dict[str, Any]] = []
    val: list[dict[str, Any]] = []
    test: list[dict[str, Any]] = []
    for label in sorted(buckets, key=str):
        bucket = buckets[label]
        rng.shuffle(bucket)
        n = len(bucket)
        n_test = min(n, int(round(n * test_ratio)))
        n_val = min(n - n_test, int(round(n * val_ratio)))
        test.extend(bucket[:n_test])
        val.extend(bucket[n_test : n_test + n_val])
        train.extend(bucket[n_test + n_val :])

    rng.shuffle(train)
    rng.shuffle(val)
    rng.shuffle(test)
    return train, val, test


def _fit_encoder(
    train_records: Sequence[Mapping[str, Any]],
    numeric_keys: Sequence[str],
    categorical_keys: Sequence[str],
) -> tuple[dict[str, tuple[float, float]], dict[str, tuple[str, ...]], list[str]]:
    num_stats: dict[str, tuple[float, float]] = {}
    for key in numeric_keys:
        vals = [float(rec[key]) for rec in train_records if rec.get(key) is not None]
        if not vals:
            raise ValueError(f"Numeric column '{key}' has no non-None values")
        mean = sum(vals) / len(vals)
        var = sum((v - mean) ** 2 for v in vals) / len(vals)
        std = math.sqrt(var)
        num_stats[key] = (mean, std if std > 0.0 else 1.0)

    categories: dict[str, tuple[str, ...]] = {}
    for key in categorical_keys:
        categories[key] = tuple(
            sorted({str(rec[key]) for rec in train_records if rec.get(key) is not None})
        )

    names = [f"num:{k}" for k in numeric_keys]
    for key in categorical_keys:
        for cat in categories[key]:
            names.append(f"cat:{key}={cat}")
    return num_stats, categories, names


def _transform_records(
    records: Sequence[Mapping[str, Any]],
    numeric_keys: Sequence[str],
    categorical_keys: Sequence[str],
    num_stats: Mapping[str, tuple[float, float]],
    categories: Mapping[str, tuple[str, ...]],
) -> list[list[float]]:
    vectors: list[list[float]] = []
    for rec in records:
        row: list[float] = []
        for key in numeric_keys:
            mean, std = num_stats[key]
            raw = rec.get(key)
            row.append(0.0 if raw is None else (float(raw) - mean) / std)
        for key in categorical_keys:
            raw_cat = rec.get(key)
            val_str = None if raw_cat is None else str(raw_cat)
            for cat in categories[key]:
                row.append(1.0 if val_str == cat else 0.0)
        vectors.append(row)
    return vectors


def diagnose_fit(
    train_f1: float,
    val_f1: float,
    *,
    underfit_threshold: float = 0.65,
    overfit_gap: float = 0.15,
) -> str:
    """Classify learning curve health as 'UNDERFITTING', 'OVERFITTING', or 'HEALTHY'."""
    if train_f1 < underfit_threshold and val_f1 < underfit_threshold:
        return "UNDERFITTING"
    if (train_f1 - val_f1) >= overfit_gap:
        return "OVERFITTING"
    return "HEALTHY"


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
    """Run leak-free stratified split, encoding, logistic regression, threshold tuning, and diagnostics."""
    if not records:
        raise ValueError("records must not be empty")
    if not thresholds:
        raise ValueError("thresholds must not be empty")
    if val_ratio < 0.0 or test_ratio < 0.0 or (val_ratio + test_ratio) >= 1.0:
        raise ValueError("val_ratio and test_ratio must be >= 0 and sum to < 1.0")
    if lr <= 0.0:
        raise ValueError("lr must be > 0.0")
    if epochs < 1:
        raise ValueError("epochs must be >= 1")

    train_recs, val_recs, test_recs = _stratified_split(
        records, label_key=label_key, val_ratio=val_ratio, test_ratio=test_ratio, seed=seed
    )
    if not train_recs or not val_recs or not test_recs:
        raise ValueError("train, val, and test splits must all be non-empty")

    num_stats, categories, feature_names = _fit_encoder(
        train_recs, numeric_keys, categorical_keys
    )
    x_train = _transform_records(train_recs, numeric_keys, categorical_keys, num_stats, categories)
    x_val = _transform_records(val_recs, numeric_keys, categorical_keys, num_stats, categories)
    x_test = _transform_records(test_recs, numeric_keys, categorical_keys, num_stats, categories)

    y_train = [int(r[label_key]) for r in train_recs]
    y_val = [int(r[label_key]) for r in val_recs]
    y_test = [int(r[label_key]) for r in test_recs]

    n_features = len(feature_names)
    weights = [0.0] * n_features
    bias = 0.0
    n_train = len(x_train)
    train_losses: list[float] = []

    for _ in range(epochs):
        epoch_loss = 0.0
        dw = [0.0] * n_features
        db = 0.0
        for x, y in zip(x_train, y_train, strict=True):
            z = bias + sum(w * xi for w, xi in zip(weights, x, strict=True))
            p = _sigmoid(z)
            p_clip = min(max(p, 1e-12), 1.0 - 1e-12)
            epoch_loss += -(y * math.log(p_clip) + (1 - y) * math.log(1.0 - p_clip))
            err = p - y
            db += err
            for j, xi in enumerate(x):
                dw[j] += err * xi
        train_losses.append(epoch_loss / n_train)
        bias -= lr * (db / n_train)
        for j in range(n_features):
            weights[j] -= lr * (dw[j] / n_train)

    def _predict_probs(xs: Sequence[Sequence[float]]) -> list[float]:
        return [
            _sigmoid(bias + sum(w * xi for w, xi in zip(weights, x, strict=True)))
            for x in xs
        ]

    p_train = _predict_probs(x_train)
    p_val = _predict_probs(x_val)
    p_test = _predict_probs(x_test)

    candidates: list[tuple[float, ChurnMetrics]] = []
    for t in thresholds:
        if not (0.0 <= t <= 1.0):
            raise ValueError(f"Threshold {t} must be in [0.0, 1.0]")
        preds = [1 if s >= t else 0 for s in p_val]
        m = _compute_metrics(y_val, preds)
        if min_precision is not None and m.precision < min_precision:
            continue
        if min_recall is not None and m.recall < min_recall:
            continue
        candidates.append((float(t), m))

    if not candidates:
        raise ValueError("No threshold satisfies min_precision/min_recall constraints")

    chosen_threshold, val_metrics = max(
        candidates, key=lambda item: (item[1].f1, item[1].recall, item[0])
    )
    train_metrics = _compute_metrics(y_train, [1 if s >= chosen_threshold else 0 for s in p_train])
    test_metrics = _compute_metrics(y_test, [1 if s >= chosen_threshold else 0 for s in p_test])
    fit_diagnosis = diagnose_fit(train_metrics.f1, val_metrics.f1)

    return ChurnDiagnosticsReport(
        split_sizes={"train": len(train_recs), "val": len(val_recs), "test": len(test_recs)},
        feature_names=feature_names,
        chosen_threshold=chosen_threshold,
        train_metrics=train_metrics,
        val_metrics=val_metrics,
        test_metrics=test_metrics,
        fit_diagnosis=fit_diagnosis,
        train_losses=train_losses,
    )
