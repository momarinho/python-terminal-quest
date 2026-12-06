## Essential Python: `Decimal`, `match/case`, Frozen Dataclasses & `Protocol`

Financial and domain-driven Python services combine exact base-10 arithmetic, structural pattern matching, immutable slotted records, and structural ports (`Protocol`) so business rules stay deterministic and decoupled from infrastructure.

### Core Mechanics
1. **Exact `Decimal` + `ROUND_HALF_UP`:** Parse money from strings (`Decimal(amount_str)`), never binary `float`, and quantize to `Decimal("0.01")` with `ROUND_HALF_UP`.
2. **Bool-Safe `match/case`:** Because `bool` subclasses `int`, `case {"tier": "enterprise", "volume": int(vol)}` matches `volume: True` unless guarded with `if not isinstance(vol, bool) and vol >= 100_000`.
3. **Immutable Slotted Value Objects:** `@dataclass(frozen=True, slots=True)` prevents accidental mutation (`FrozenInstanceError`) and eliminates per-instance `__dict__` overhead.
4. **Structural `Protocol` Ports & Exception Chaining:** Depend on a `Protocol` rather than concrete adapters, and wrap low-level failures using `raise PricingError(...) from exc` so `__cause__` is preserved for diagnostics.

### Contract (`pricing.py`)
* **`PricingError(RuntimeError)`:** Domain error raised on invalid amounts, unsupported rules, invalid overrides, or sink failures.
* **`@dataclass(frozen=True, slots=True) class ChargeQuote`:** Fields `gross: Decimal`, `fee: Decimal`, `net: Decimal`, `rate: Decimal`, `tags: tuple[str, ...] = ()`.
* **`class QuoteSinkProtocol(Protocol)`:** Defines `def record(self, topic: str, payload: dict[str, object]) -> str: ...`.
* **`resolve_tier_rate(rule: dict[str, object]) -> Decimal`:**
  * `{"tier": "enterprise", "volume": int(vol)}` with `not isinstance(vol, bool) and vol >= 100_000` -> `Decimal("0.0125")`
  * `{"tier": "enterprise"}` -> `Decimal("0.0175")`
  * `{"tier": "growth", "high_risk": True}` -> `Decimal("0.0350")`
  * `{"tier": "growth"}` -> `Decimal("0.0250")`
  * `{"tier": "starter"}` -> `Decimal("0.0290")`
  * Any other shape -> raise `ValueError`.
* **`quote_and_record(sink: QuoteSinkProtocol, amount_str: str, rule: dict[str, object], *, override_rate: Decimal | None = None, tags: list[str] | None = None) -> tuple[ChargeQuote, str]`:**
  * Parse `amount_str` as `Decimal`, quantize to `Decimal("0.01")` (`ROUND_HALF_UP`), chaining `InvalidOperation`/`TypeError`/`ValueError` into `PricingError`. Reject quantized amounts `<= 0` with `PricingError`.
  * Validate `override_rate` in `[0, 1)` (raising `PricingError` otherwise), or call `resolve_tier_rate(rule)` (chaining `ValueError` into `PricingError`).
  * Compute `fee = (amount * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)` and `net = amount - fee`.
  * Construct `ChargeQuote(gross=amount, fee=fee, net=net, rate=rate, tags=tuple(tags) if tags is not None else ())`.
  * Publish to `sink.record("pricing.quotes", {"gross": str(quote.gross), "fee": str(quote.fee), "net": str(quote.net), "rate": str(quote.rate), "tags": list(quote.tags)})`, chaining any `Exception` into `PricingError`, and return `(quote, receipt)`.
