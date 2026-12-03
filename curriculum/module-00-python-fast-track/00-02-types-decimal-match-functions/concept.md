## Fast-Track: Exact `Decimal`, `match/case` & Safe Function Signatures

Python `bool` subclasses `int`, `float` drifts on base-10 cents, and mutable defaults (`tags=[]`) leak state across invocations.

```python
from decimal import ROUND_HALF_UP, Decimal

def calc_tax(raw_price: str, *, notes: list[str] | None = None) -> Decimal:
    cents = Decimal(raw_price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return cents * Decimal("0.08")
```

### Contract (`pricing.py`)
Implement two clean functions:

1. **`resolve_tier_rate(rule: dict[str, object]) -> Decimal`:**
   * Use structural `match rule:` pattern matching:
     - `{"tier": "enterprise", "volume": int(vol)}` where `not isinstance(vol, bool) and vol >= 100_000` -> `Decimal("0.0125")`
     - `{"tier": "enterprise"}` -> `Decimal("0.0175")`
     - `{"tier": "growth", "high_risk": True}` -> `Decimal("0.0350")`
     - `{"tier": "growth"}` -> `Decimal("0.0250")`
     - `{"tier": "starter"}` -> `Decimal("0.0290")`
     - Any unrecognized shape raises `ValueError(f"Unsupported rule: {rule!r}")`.

2. **`quote_charge(amount_str: str, rule: dict[str, object], *, override_rate: Decimal | None = None, tags: list[str] | None = None) -> dict[str, object]`:**
   * Parse `amount = Decimal(amount_str).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)`; catch `(InvalidOperation, TypeError, ValueError)` and raise `ValueError` chained `from exc`. Reject `amount <= 0` with `ValueError`.
   * Enforce keyword-only `override_rate`: if `is not None`, require `Decimal("0") <= override_rate < Decimal("1")` (else `ValueError`); otherwise call `resolve_tier_rate(rule)`.
   * Compute `fee = (amount * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)` and `net = amount - fee`.
   * Return `{"gross": amount, "fee": fee, "net": net, "rate": rate, "tags": list(tags) if tags is not None else []}`—never sharing mutable default lists across calls.
