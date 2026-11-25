## Boss Fight: Multi-File Fee & Policy Evaluator Engine

Your payment platform processes merchant payouts under strict tier policies and compliance gates. A naive prototype used floating-point arithmetic, swallowed invalid rule shapes, and lacked deterministic summary formatting.

### Architecture (`models.py` + `engine.py`)
* `models.py` defines the domain exception `PolicyEvaluationError` and `resolve_fee_rate(policy)`.
* `engine.py` imports `PolicyEvaluationError` and `resolve_fee_rate` from `models`, parses inputs into exact `Decimal`s (`ROUND_HALF_UP`, catching `decimal.InvalidOperation`—the exception `Decimal(...)` raises on non-numeric strings), enforces compliance checks, and formats an audit summary row.

### Rules & Contract
1. **Policy Routing (`models.py` -> `resolve_fee_rate(policy)`):**
   * `{"tier": "enterprise", "monthly_volume": int(v)}` with `not isinstance(v, bool) and v >= 100_000` -> `Decimal("0.0125")`
   * `{"tier": "enterprise"}` -> `Decimal("0.0175")`
   * `{"tier": "growth", "high_risk": True}` -> `Decimal("0.0350")`
   * `{"tier": "growth"}` -> `Decimal("0.0250")`
   * `{"tier": "starter"}` -> `Decimal("0.0290")`
   * Any other policy shape raises `PolicyEvaluationError`.
2. **Fee Evaluation (`engine.py` -> `evaluate_payout(...)`):**
   * Strip `merchant`; raise `PolicyEvaluationError` if blank.
   * Convert `amount_str` to `Decimal` quantized to `Decimal("0.01")` (`ROUND_HALF_UP`), catching `(InvalidOperation, TypeError, ValueError)` and chaining `raise PolicyEvaluationError(...) from exc`; reject `amount <= 0` with `PolicyEvaluationError`.
   * Enforce `checks` (non-empty list of booleans—all must be `True`, else raise `PolicyEvaluationError("Compliance gate failed")`).
   * If keyword-only `override_rate` is provided (`is not None`), validate `Decimal("0") <= override_rate < Decimal("1")` (else raise `PolicyEvaluationError`) and use it instead of `resolve_fee_rate(policy)`.
   * Compute `fee = (amount * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)` and `net = amount - fee`.
   * Return `{"merchant": merchant.strip(), "gross": amount, "fee": fee, "net": net, "rate": rate}`.
3. **Summary Formatting (`engine.py` -> `format_payout_summary(result)`):**
   * Return `f"{merchant:<14} | gross={gross:>9.2f} | fee={fee:>7.2f} | net={net:>9.2f}"`.
