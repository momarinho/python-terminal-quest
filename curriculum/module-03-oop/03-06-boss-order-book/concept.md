## Boss Fight: Extensible Order Book Domain

Trading and matching engines depend on strict domain invariants, deterministic ordering, and pluggable execution policies.

### Multi-File Architecture (`models.py` + `strategies.py` + `book.py`)
*(Starter note: `Order.with_qty`, `MatchingStrategy(Protocol)`, `OrderBook.__len__`, and `OrderBook.__iter__` are pre-scaffolded—plus `typing.Literal["BUY", "SELL"]` constrains string literals to an exact allowed set and `dataclasses.replace(self, qty=new_qty)` creates a modified copy of a frozen dataclass.)*

1. **`models.py`**:
   * `@dataclass(frozen=True) class Order`: `order_id: str`, `side: Literal["BUY", "SELL"]`, `price: Decimal`, `qty: int`, `seq: int = 0`. Validate non-empty `order_id`, `side in {"BUY", "SELL"}`, `price > 0`, `qty > 0`, `seq >= 0` in `__post_init__` (using `isinstance(..., bool)` guard on ints is good practice). `with_qty(self, new_qty: int)` returns `replace(self, qty=new_qty)`.
   * `@dataclass(frozen=True) class TradeFill`: `buy_id: str`, `sell_id: str`, `price: Decimal`, `qty: int`.
2. **`strategies.py`**:
   * `MatchingStrategy(Protocol)` (pre-written): `match(self, incoming: Order, resting: list[Order]) -> tuple[list[TradeFill], list[Order], Order | None]` returning `(fills, updated_resting, remaining_order_or_none)`.
   * `PriceTimeStrategy.match` algorithm:
     1. Partition/filter `resting` into non-crossing (or same-side) orders vs. eligible opposite-side crossing orders (`sell.price <= incoming.price` for `BUY`; `buy.price >= incoming.price` for `SELL`).
     2. Sort eligible counter-orders by `(order.price, order.seq)` for `BUY` incoming (lowest ask first) or `(-order.price, order.seq)` for `SELL` incoming (highest bid first).
     3. Iterate in priority order while `remaining_qty > 0`: fill `trade_qty = min(remaining_qty, counter.qty)`, record `TradeFill` using the **resting** counter-order's `price`, decrement `remaining_qty`, and keep any partially filled counter-order via `counter.with_qty(counter.qty - trade_qty)`.
     4. Rebuild `updated_resting` preserving remaining unconsumed orders and partial fills ordered by `seq` ascending; return `(fills, updated_resting, incoming.with_qty(remaining_qty) if remaining_qty > 0 else None)`.
   * `ImmediateOrCancelStrategy`: uses the same price-time matching priority, but **never** adds an unfilled remainder to the resting book (always returns `None` for remainder).
3. **`book.py`**:
   * `OrderBook(strategy: MatchingStrategy | None = None)` (defaults to `PriceTimeStrategy()`):
     * `submit(order: Order) -> list[TradeFill]`: rejects duplicate active `order_id`s with `ValueError`, runs `strategy.match(...)`, updates resting orders, returns fills.
     * `cancel(order_id: str) -> bool`: removes resting order and returns `True`, or `False` if absent.
     * `best_bid() -> Decimal | None` / `best_ask() -> Decimal | None`
     * Pre-written `__len__() -> int` (resting order count) and `__iter__() -> Iterator[Order]` (yielding resting orders sorted by `seq` ascending).
