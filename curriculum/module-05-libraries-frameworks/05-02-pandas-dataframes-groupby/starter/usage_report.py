import pandas as pd


def clean_and_summarize_usage(raw_df: pd.DataFrame) -> pd.DataFrame:
    """Clean dirty LLM usage rows ('tenant', 'tokens', 'cost_usd') and aggregate per tenant.

    Returns columns ['tenant', 'total_tokens', 'total_cost_usd', 'request_count'] with int
    dtypes for token/request counts, total_cost_usd rounded to 4 decimals, ordered by
    total_cost_usd desc, tenant asc.
    """
    # TODO: copy df, strip tenant, coerce tokens/cost_usd, drop NA/negatives, groupby tenant
    _ = pd
    return pd.DataFrame(columns=["tenant", "total_tokens", "total_cost_usd", "request_count"])
