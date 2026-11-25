## Concept: Operators & Exact `Decimal` Precision

Python gives you both true division (`/`) and floor division (`//`, paired with `%` or `divmod()`), plus exact base-10 arithmetic via the standard library `decimal` module.

### Why Binary `float` Fails Monetary & Ratio Math
Standard `float` values use IEEE-754 binary representations, so `0.1 + 0.2 == 0.30000000000000004`. Worse, constructing `Decimal(0.1)` passes that binary approximation directly into `Decimal`! Always construct `Decimal` from a **`str`** (or `int`).

```python
from decimal import Decimal, ROUND_HALF_UP

def compute_reagent_dose(
    grams_per_liter: str,
    liters: int,
    purity_pct: str,
) -> Decimal:
    base = Decimal(grams_per_liter) * Decimal(liters)
    purity_factor = Decimal(purity_pct) / Decimal("100")
    raw_dose = base * purity_factor
    return raw_dose.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
```

### Provided Starter Context (`list[Decimal]`, `range()`, `divmod()`, `ValueError`)
In `invoice_math.py`, the input validation (`if quantity < 0: raise ValueError(...)`, `if count <= 0 or total < 0: raise ValueError(...)`), `divmod(total_cents, count)`, and the `for idx in range(count):` loop building `list[Decimal]` are **already scaffolded for you** (loops and lists are covered in `01-04` and `02-01`).

### Rules, Bounds & Cent-Splitting Contract
* Never mix `float` and `Decimal` in `+`, `-`, `*`, `/` (raises `TypeError`).
* `.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)` rounds predictably to 2 decimal places instead of Python's default banker's rounding (`ROUND_HALF_EVEN`).
* **`compute_invoice_total`:** Reject `quantity < 0` with `ValueError`; apply `discount_pct` first (`subtotal * (Decimal("1") - discount / Decimal("100"))`), then apply `tax_pct` (`* (Decimal("1") + tax / Decimal("100"))`), and quantize with `ROUND_HALF_UP`.
* **`split_installments`:** Reject `count <= 0` or `total < 0` with `ValueError`; distribute `remainder` extra cents (`1` cent each to the first `remainder` installments, e.g., `$10.00 / 3 -> [3.34, 3.33, 3.33]`) and convert each `cents` integer back to a 2-decimal `Decimal` (`(Decimal(cents) / _HUNDRED).quantize(_TWO_PLACES)`).

### Challenge
Implement `compute_invoice_total` and `split_installments` in `invoice_math.py` using `Decimal` constructed from strings/ints and `ROUND_HALF_UP` rounding.
