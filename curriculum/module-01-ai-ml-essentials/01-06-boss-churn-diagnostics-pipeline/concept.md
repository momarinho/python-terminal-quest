# Boss Fight: Customer Churn Evaluation & Baseline ML Diagnostics Pipeline

Customer engagements fail when teams skip baselines, leak test statistics into preprocessing, or ship a `0.50` threshold without checking precision/recall trade-offs. In this Boss Fight, you will assemble a complete, 100% offline baseline ML diagnostics pipeline in `pipeline.py`.

## Pipeline Architecture

1. **Stratified Split**: Partition raw customer records into `train`, `val`, and `test` using a local `random.Random(seed)` while preserving class ratios.
2. **Leak-Free Feature Encoding**: Fit numeric `(mean, population std)` and sorted one-hot categorical vocabularies on `train` **only**, then transform `train`, `val`, and `test`. Missing numeric values impute to `0.0` (training mean); constant numeric columns use `std = 1.0`; unseen categories map to all-`0.0`.
3. **Logistic Regression Training**: Train `p = sigmoid(dot(w, x) + b)` for `epochs` using full-batch gradient descent with binary cross-entropy (log-loss, clipping probabilities to `[1e-12, 1.0 - 1e-12]`):
   - `dw_j = (1 / N) * sum((p_i - y_i) * x_{i,j})`
   - `db = (1 / N) * sum(p_i - y_i)`
   - Record pre-update log-loss at each epoch into `train_losses`.
4. **Validation Threshold Tuning**: Evaluate candidate `thresholds` on `val` probabilities, filtering by optional `min_precision` / `min_recall` floors, and select the threshold maximizing `f1` (ties broken by highest `recall`, then highest `threshold`).
5. **Held-Out Test Evaluation & Fit Diagnosis**:
   - Compute `train_metrics`, `val_metrics`, and `test_metrics` using the `chosen_threshold` (never tune on `test`).
   - `diagnose_fit(train_f1, val_f1, *, underfit_threshold=0.65, overfit_gap=0.15)`:
     - `"UNDERFITTING"` if `train_f1 < underfit_threshold and val_f1 < underfit_threshold`
     - `"OVERFITTING"` if `(train_f1 - val_f1) >= overfit_gap`
     - `"HEALTHY"` otherwise

## Public Contract (`pipeline.py`)

- `ChurnMetrics(tp, fp, tn, fn, accuracy, precision, recall, f1)`: `@dataclass(frozen=True, slots=True)`.
- `ChurnDiagnosticsReport(split_sizes, feature_names, chosen_threshold, train_metrics, val_metrics, test_metrics, fit_diagnosis, train_losses)`: `@dataclass(frozen=True, slots=True)`.
- `diagnose_fit(train_f1, val_f1, *, underfit_threshold=0.65, overfit_gap=0.15) -> str`
- `run_churn_diagnostics(records, *, numeric_keys, categorical_keys, label_key="churn", val_ratio=0.2, test_ratio=0.2, seed=42, lr=0.2, epochs=40, thresholds=(0.3, 0.4, 0.5, 0.6, 0.7), min_recall=None, min_precision=None) -> ChurnDiagnosticsReport`:
  - Raises `ValueError` on empty `records`, invalid split ratios, `lr <= 0`, `epochs < 1`, empty `thresholds`, or if no threshold meets `min_recall`/`min_precision`.
  - Raises `KeyError` if any record lacks `label_key`.
