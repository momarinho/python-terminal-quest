## Legacy Refactor: Decoupling a Billing God-Function

Open `legacy_billing.py`—there are **no `# TODO` stubs**. It is a working legacy module whose happy path already passes characterization checks, yet it carries three classic production hazards:

1. **Module-level mutable state (`_LEDGER`, `_PROMO_CACHE`):** Two services or parallel test runs silently share and mutate the same in-memory ledger.
2. **Hardcoded `datetime.now(UTC)`:** Impossible to assert deterministic timestamps in unit tests without monkeypatching globals.
3. **Mutated reference leaks:** Returning internal `dict` references lets callers corrupt persisted ledger entries.

### Refactoring Contract (`legacy_billing.py`)
Refactor the module cleanly while preserving backward compatibility for `process_legacy_invoice(...)` and **removing both module-level `_LEDGER` and `dump_legacy_ledger()` completely** (tests assert `not hasattr(legacy_billing, "_LEDGER")` and `dump_legacy_ledger` must not remain):

1. **Domain Error & Protocols:**
   * `BillingError(Exception)` raised when `customer_id.strip()` is blank, `amount_str` cannot be quantized to a positive `Decimal("0.01")` (`ROUND_HALF_UP`, chained `from exc`), or `promo_code` is unrecognized.
   * `InvoiceRepository(Protocol)` defining `save(self, record: dict[str, object]) -> None` and `list_by_customer(self, customer_id: str) -> list[dict[str, object]]`. It uses structural subtyping for static type checkers (`@runtime_checkable` is **not** required).
   * Supported promo rates (case-insensitive after `.strip().upper()`): `"WELCOME10"` (`Decimal("0.10")`), `"VIP20"` (`Decimal("0.20")`), or `None`/blank string (`Decimal("0.00")`).

2. **Isolated Repository (`InMemoryInvoiceRepository`):**
   * Stores records inside an **instance-private** structure (never a module global or mutable default argument).
   * `list_by_customer(self, customer_id: str)` strips whitespace (`customer_id.strip()`) before comparing against each stored record's `"customer_id"` (which is already stored stripped).
   * Both `save(...)` and `list_by_customer(...)` store/return shallow copies (`dict(record)`) so external mutations cannot corrupt repository state.

3. **Decoupled Service (`BillingService(repo: InvoiceRepository, clock: Callable[[], datetime] = ...)`):**
   * `clock` defaults to an internal UTC clock helper returning `datetime.now(UTC)` (e.g., `_default_utc_clock`; it is an internal default, **not** a required public export).
   * `process_invoice(self, customer_id: str, amount_str: str, promo_code: str | None = None) -> dict[str, object]`
   * Computes `subtotal`, `discount = (subtotal * rate).quantize(Decimal("0.01"), ROUND_HALF_UP)`, `total = subtotal - discount`, `recorded_at = self._clock().isoformat()`, and `receipt = f"{cleaned_id} | total={total:.2f} | promo={normalized_promo or 'NONE'}"`.
   * Persists a copy to `self._repo` and returns a copy of the record dict (`customer_id`, `subtotal`, `discount`, `total`, `promo`, `recorded_at`, `receipt`).

4. **Backward-Compatible Wrapper (`process_legacy_invoice`):**
   * Signature: `process_legacy_invoice(customer_id: str, amount_str: str, promo_code: str | None = None, *, clock: Callable[[], datetime] | None = None, repo: InvoiceRepository | None = None) -> dict[str, object]`.
   * Delegates to `BillingService(repo=repo if repo is not None else InMemoryInvoiceRepository(), clock=clock if clock is not None else <internal UTC clock>)`—with `_LEDGER` and `dump_legacy_ledger()` removed.
