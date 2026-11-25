## Concept: Tabular Cleaning & `groupby` Reporting with `pandas`

Real CSV exports arrive with whitespace, missing cells, and malformed numbers. Pandas handles vectorized cleaning and SQL-style `groupby` aggregations cleanly when you chain explicit transformations.

### Safe Coercion & `groupby(...).agg(...)`
```python
import pandas as pd

def summarize_crops(raw_df: pd.DataFrame) -> pd.DataFrame:
    df = raw_df.copy()
    df["region"] = df["region"].astype("string").str.strip()
    df["yield_kg"] = pd.to_numeric(df["yield_kg"], errors="coerce")
    clean = df.dropna(subset=["region", "yield_kg"])
    clean = clean[clean["region"] != ""]
    clean = clean[clean["yield_kg"] >= 0]
    return (
        clean.groupby("region", as_index=False)
        .agg(total_kg=("yield_kg", "sum"), samples=("yield_kg", "count"))
        .sort_values("total_kg", ascending=False)
        .reset_index(drop=True)
    )
```

* Always work on `raw_df.copy()` so caller DataFrames aren't mutated in place.
* `pd.to_numeric(..., errors="coerce")` turns bad strings (`"N/A"`) into `NaN` rather than crashing.

### Challenge
Implement `clean_and_summarize_usage(raw_df: pd.DataFrame) -> pd.DataFrame` in `usage_report.py`:
* **Input columns:** `"tenant"`, `"tokens"`, `"cost_usd"`.
* Strip `"tenant"` strings and drop null or blank (`""`) tenants, coerce `"tokens"` / `"cost_usd"` with `errors="coerce"`, and drop `NA` or negative values (`tokens < 0` or `cost_usd < 0`).
* Group by `"tenant"` returning columns `["tenant", "total_tokens", "total_cost_usd", "request_count"]` (with `total_tokens` & `request_count` cast to `int`, `total_cost_usd` rounded with `round(4)`, ordered by `total_cost_usd` desc then `tenant` asc), or an empty DataFrame with those exact columns if nothing valid remains.
