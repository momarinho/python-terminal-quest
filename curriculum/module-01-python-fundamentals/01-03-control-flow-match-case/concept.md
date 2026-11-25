## Concept: Control Flow, Truthiness & Structural `match`/`case`

In Python, `None`, `0`, `0.0`, `""`, `[]`, and `{}` are all **falsy**—which means `if retries:` skips `retries = 0` just as if it were `None`! Whenever `0` is a valid numeric value, check `is None` / `is not None` explicitly.

### Quick Dictionary Primer (Before Module 2)
Python dictionaries (`dict[str, object]`) map string keys to values inside curly braces: `{"type": "http", "status": 429}`. You can match those key-value shapes directly with `match`/`case` without writing manual `event.get(...)` chains.

### Structural Pattern Matching (`match`/`case`)
Python's `match`/`case` inspects dictionary shapes, types, and guard conditions (`if ...`) in order from top to bottom:

```python
def dispatch_train_signal(signal: dict[str, object]) -> str:
    match signal:
        case {"kind": "emergency", "line": str(line)}:
            return f"HALT:{line}"
        case {"kind": "delay", "minutes": int(mins)} if mins >= 15:
            return "REROUTE"
        case {"kind": "delay", "minutes": int()}:
            return "HOLD"
        case _:
            return "UNKNOWN"
```

* Dict patterns match **at least** the specified keys (extra keys in `signal` are allowed).
* Guard clauses (`if ...`) run only after the pattern structure matches.

### Challenge
In `webhook_router.py`, the first two `5xx` `P1_RETRY` (`0 <= retries < 3`) and `P1_PAGE` branches are already scaffolded to show how `0` retries is handled safely. Add the remaining routing cases before `case _:` so `route_event(event)` routes all 5 rules:
1. `{"type": "http", "status": int(status), "critical": True, "retries": int(retries)}` with `500 <= status < 600` and `0 <= retries < 3` -> `"P1_RETRY"` *(provided)*
2. `{"type": "http", "status": int(status)}` with `500 <= status < 600` -> `"P1_PAGE"` *(provided)*
3. `{"type": "http", "status": 429}` -> `"RATE_LIMIT"`
4. `{"type": "billing", "amount_cents": int(amount)}` with `amount > 0` -> `"LEDGER_POST"`
5. `{"type": "heartbeat"}` -> `"OK"`
6. Any other shape -> `"IGNORE"` *(provided)*
