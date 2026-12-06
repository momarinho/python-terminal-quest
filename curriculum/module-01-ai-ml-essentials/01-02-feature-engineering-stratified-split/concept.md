# Feature Engineering, One-Hot Encoding & Leak-Free Stratified Split

In production ML engagements, **data leakage** is one of the fastest ways to ship a model that looks great in a notebook and collapses in front of the customer. Leakage happens whenever information from the validation or test split influences preprocessing parameters—such as scaling means, standard deviations, or categorical vocabularies.

## Why Stratified Splitting Comes First

Customer datasets (churn, fraud, support escalation) are often **imbalanced**. A purely random split can accidentally starve the validation or test split of minority-class examples. **Stratified splitting** partitions records per class label first so that `train`, `val`, and `test` each preserve the original class proportions, using a local seeded `random.Random(seed)` for reproducibility without mutating global RNG state.

## Leak-Free `fit` vs. `transform`

Preprocessing transformers must separate parameter estimation from feature conversion:
1. **`fit(train_records)`**: Computes per-feature statistics (numeric `mean` and population `std`, plus sorted unique categorical values) **exclusively** from `train_records`.
2. **`transform(records)`**: Applies those frozen training statistics to `train`, `val`, `test`, or live serving payloads.
   - Missing numeric values (`None`) are imputed with the training `mean` (yielding a standardized value of `0.0`).
   - Constant numeric columns (`std == 0.0`) use `1.0` as the denominator to avoid division by zero.
   - Unseen categories or `None` in `transform()` produce an all-zero one-hot slice rather than leaking new columns or crashing at inference time.

## Public Contract (`features.py`)

- `DatasetSplit(train, val, test)`: `@dataclass(frozen=True, slots=True)` holding `list[dict[str, Any]]` for each split.
- `stratified_split(records, *, label_key, val_ratio=0.2, test_ratio=0.2, seed=42) -> DatasetSplit`:
  - Raises `ValueError` if `records` is empty or ratios are negative / sum to `>= 1.0`.
  - Raises `KeyError` if any record lacks `label_key`.
  - Per-class counts: `n_test = min(n, int(round(n * test_ratio)))`, `n_val = min(n - n_test, int(round(n * val_ratio)))`, remainder in `train`.
- `TabularEncoder(numeric_keys, categorical_keys)`:
  - `fit(train_records) -> TabularEncoder`: raises `ValueError` if `train_records` is empty or a numeric column has no non-`None` values.
  - `transform(records) -> list[list[float]]`: raises `RuntimeError` if called before `fit()`.
  - `fit_transform(train_records) -> list[list[float]]`
  - `feature_names() -> list[str]`: raises `RuntimeError` if called before `fit()`. Returns `num:<key>` followed by `cat:<key>=<category>` in deterministic order.
