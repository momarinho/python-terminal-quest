## Concept: Unidirectional Module Layering & Circular Imports

This workspace organizes a small service into three sibling modules (`domain.py`, `ports.py`, and `service.py`) without packaging boilerplate. (When shipping an installable library or multi-package service, teams typically place these modules under a PEP 621 `src/<pkg>/` layout managed by `pyproject.toml` and `uv` so tests import the installed package rather than accidental directory shadows.)

### Breaking Circular Imports (`domain` ← `ports` ← `service`)
Circular imports happen when `domain.py` imports `service.py` while `service.py` imports `domain.py`. Fix them with **Dependency Inversion** across the three flat modules:
1. `domain.py` defines pure models/entities (with `__post_init__` domain invariants) and **zero** imports from `ports.py` or `service.py`.
2. `ports.py` defines `Protocol` contracts and imports domain types **only inside `if TYPE_CHECKING:`** (paired with `from __future__ import annotations` so annotations stay lazy at runtime).
3. `service.py` imports both `domain` and `ports`—never the reverse!

```python
from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ports import CatalogPort  # Only evaluated by static type checkers!

def format_catalog_entry(isbn: str, title: str) -> str:
    return f"{isbn}: {title}"
```

### Challenge
Break the circular import across `domain.py`, `ports.py`, and `service.py`, enforce unidirectional layer boundaries (`domain <- ports <- service`), and implement `DispatchService`:
* **`domain.py` (`ShipmentOrder`):** remove the circular `service` import (and never import `ports` or `service`, even inside `TYPE_CHECKING`) and enforce non-empty `order_id.strip()` and `destination.strip()` in `__post_init__`, raising `ValueError` if either is blank (default `status: str = "DISPATCHED"`).
* **`ports.py` (`CarrierPort`):** never import `service`, keep `from __future__ import annotations`, and move `from domain import ShipmentOrder` inside `if TYPE_CHECKING:` (the test suite inspects AST boundaries across `domain.py`/`ports.py` and verifies importing `ports` in a fresh process does not load `domain` or `service`).
* **`service.py` (`DispatchService(carrier: CarrierPort)`):**
  * `dispatch(order_id, destination) -> tuple[ShipmentOrder, str]`: strip whitespace from `order_id` and `destination`, construct `ShipmentOrder(order_id, destination, status="DISPATCHED")`, book it via `self.carrier.book_shipment(order)` to get `tracking_code`, append `(order.order_id, tracking_code)` to history, and return `(order, tracking_code)`.
  * `dispatch_batch(items) -> list[tuple[ShipmentOrder, str]]`: dispatch each `(order_id, destination)` pair in sequence and return the list of `(order, tracking_code)` results.
  * `booked_history() -> list[tuple[str, str]]`: return a shallow copy of the recorded `(order_id, tracking_code)` entries in dispatch order.
