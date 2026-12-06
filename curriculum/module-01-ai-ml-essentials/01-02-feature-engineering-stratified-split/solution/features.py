from __future__ import annotations

import math
import random
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class DatasetSplit:
    """Stratified train/val/test record partitions."""

    train: list[dict[str, Any]]
    val: list[dict[str, Any]]
    test: list[dict[str, Any]]


def stratified_split(
    records: Sequence[Mapping[str, Any]],
    *,
    label_key: str,
    val_ratio: float = 0.2,
    test_ratio: float = 0.2,
    seed: int = 42,
) -> DatasetSplit:
    """Split records into stratified train/val/test partitions deterministically."""
    if not records:
        raise ValueError("records must not be empty")
    if val_ratio < 0.0 or test_ratio < 0.0 or (val_ratio + test_ratio) >= 1.0:
        raise ValueError("val_ratio and test_ratio must be >= 0 and sum to < 1.0")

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
    return DatasetSplit(train=train, val=val, test=test)


class TabularEncoder:
    """Leak-free numeric z-score + categorical one-hot encoder."""

    def __init__(
        self,
        numeric_keys: Sequence[str],
        categorical_keys: Sequence[str],
    ) -> None:
        self.numeric_keys = tuple(numeric_keys)
        self.categorical_keys = tuple(categorical_keys)
        self._numeric_stats: dict[str, tuple[float, float]] = {}
        self._categories: dict[str, tuple[str, ...]] = {}
        self._fitted = False

    def fit(self, train_records: Sequence[Mapping[str, Any]]) -> TabularEncoder:
        """Fit numeric (mean, population std) and sorted categorical vocabularies on train_records only."""
        if not train_records:
            raise ValueError("train_records must not be empty")

        numeric_stats: dict[str, tuple[float, float]] = {}
        for key in self.numeric_keys:
            vals = [float(rec[key]) for rec in train_records if rec.get(key) is not None]
            if not vals:
                raise ValueError(f"Numeric column '{key}' has no non-None values")
            mean = sum(vals) / len(vals)
            var = sum((v - mean) ** 2 for v in vals) / len(vals)
            std = math.sqrt(var)
            numeric_stats[key] = (mean, std if std > 0.0 else 1.0)

        categories: dict[str, tuple[str, ...]] = {}
        for key in self.categorical_keys:
            cats = sorted({str(rec[key]) for rec in train_records if rec.get(key) is not None})
            categories[key] = tuple(cats)

        self._numeric_stats = numeric_stats
        self._categories = categories
        self._fitted = True
        return self

    def transform(self, records: Sequence[Mapping[str, Any]]) -> list[list[float]]:
        """Transform records into float feature vectors using fitted training statistics."""
        if not self._fitted:
            raise RuntimeError("TabularEncoder must be fitted before transform()")

        vectors: list[list[float]] = []
        for rec in records:
            row: list[float] = []
            for key in self.numeric_keys:
                mean, std = self._numeric_stats[key]
                raw = rec.get(key)
                if raw is None:
                    row.append(0.0)
                else:
                    row.append((float(raw) - mean) / std)
            for key in self.categorical_keys:
                raw_cat = rec.get(key)
                val_str = None if raw_cat is None else str(raw_cat)
                for cat in self._categories[key]:
                    row.append(1.0 if val_str == cat else 0.0)
            vectors.append(row)
        return vectors

    def fit_transform(self, train_records: Sequence[Mapping[str, Any]]) -> list[list[float]]:
        """Fit on train_records and return transformed feature vectors."""
        return self.fit(train_records).transform(train_records)

    def feature_names(self) -> list[str]:
        """Return deterministic feature names: ['num:<k>', ..., 'cat:<k>=<cat>', ...]."""
        if not self._fitted:
            raise RuntimeError("TabularEncoder must be fitted before feature_names()")
        names = [f"num:{k}" for k in self.numeric_keys]
        for key in self.categorical_keys:
            for cat in self._categories[key]:
                names.append(f"cat:{key}={cat}")
        return names
