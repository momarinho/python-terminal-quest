from __future__ import annotations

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
    """Split records into stratified train/val/test partitions deterministically.

    Contract:
    - Raises ValueError if records is empty, or if val_ratio < 0, test_ratio < 0,
      or val_ratio + test_ratio >= 1.0.
    - Raises KeyError if any record is missing label_key.
    - Uses a local random.Random(seed) without mutating global random state.
    - Within each class bucket (iterated in sorted key order), computes:
        n_test = min(n, int(round(n * test_ratio)))
        n_val = min(n - n_test, int(round(n * val_ratio)))
      and assigns remaining records to train.
    """
    raise NotImplementedError("Implement stratified_split")


class TabularEncoder:
    """Leak-free numeric z-score + categorical one-hot encoder."""

    def __init__(
        self,
        numeric_keys: Sequence[str],
        categorical_keys: Sequence[str],
    ) -> None:
        self.numeric_keys = tuple(numeric_keys)
        self.categorical_keys = tuple(categorical_keys)
        self._fitted = False

    def fit(self, train_records: Sequence[Mapping[str, Any]]) -> TabularEncoder:
        """Fit numeric (mean, population std) and sorted categorical vocabularies on train_records only.

        Raises ValueError if train_records is empty or a numeric column has only None values.
        If a numeric column has population std == 0.0, store std = 1.0.
        """
        raise NotImplementedError("Implement TabularEncoder.fit")

    def transform(self, records: Sequence[Mapping[str, Any]]) -> list[list[float]]:
        """Transform records into float feature vectors using fitted training statistics.

        - Raises RuntimeError if called before fit().
        - Missing numeric values (None) impute to training mean (z-score = 0.0).
        - Unseen or None categorical values produce all-0.0 one-hot indicators.
        """
        raise NotImplementedError("Implement TabularEncoder.transform")

    def fit_transform(self, train_records: Sequence[Mapping[str, Any]]) -> list[list[float]]:
        """Fit on train_records and return transformed feature vectors."""
        raise NotImplementedError("Implement TabularEncoder.fit_transform")

    def feature_names(self) -> list[str]:
        """Return deterministic feature names: ['num:<k>', ..., 'cat:<k>=<cat>', ...].

        Raises RuntimeError if called before fit().
        """
        raise NotImplementedError("Implement TabularEncoder.feature_names")
