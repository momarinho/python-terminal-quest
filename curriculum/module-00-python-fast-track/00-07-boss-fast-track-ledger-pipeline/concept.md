## Fast-Track Boss: Atomic Decimal Ledger Pipeline

Combine every Module 0 Python 3.13 idiom into a compact, zero-float ledger aggregator (`pipeline.py`).

### Contract (`pipeline.py`)
1. **`LedgerError(RuntimeError)`:** raised on malformed CSV rows or invalid entries.
2. **`LedgerEntry`:** `@dataclass(frozen=True, slots=True)` with `account: str` and `amount: Decimal` (positive, quantized to `0.01` `ROUND_HALF_UP`). In `__post_init__`, raise `LedgerError` if `not self.account.strip()`, `not self.amount.is_finite()`, `self.amount <= 0`, or `self.amount != self.amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)`.
3. **`NotifierPort(Protocol)`:** defines `notify(self, message: str) -> None`.
4. **`run_ledger_pipeline(csv_text: str, output_path: Path, notifier: NotifierPort | None = None) -> dict[str, object]`:**
   * Stream rows from `io.StringIO(csv_text)` via `csv.DictReader` expecting columns `account` and `amount`.
   * Strip `account` (reject blank with `LedgerError`); parse `amount` as `Decimal` quantized to `Decimal("0.01")` (`ROUND_HALF_UP`), catching `(InvalidOperation, TypeError, ValueError)` and chaining `raise LedgerError(...) from exc`; reject `amount <= 0` with `LedgerError`.
   * Aggregate exact `Decimal` totals per `account` (sorted by key) and grand `total`, construct immutable `LedgerEntry` items, serialize report dict `{"count": len(entries), "total": f"{grand_total:.2f}", "by_account": {acc: f"{val:.2f}" ...}}` to `output_path` atomically (temp file in `output_path.parent` + `os.replace`).
   * If `notifier is not None`, call `notifier.notify(f"processed={len(entries)} total={grand_total:.2f}")`.
   * Return the serialized summary dict.
