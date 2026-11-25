## Concept: Structured Exceptions (`try`/`except`/`else`/`finally` & `raise ... from`)

Swallowing exceptions with bare `except Exception: return None` hides root causes in production. Instead, wrap low-level errors in meaningful domain exceptions while preserving the causal chain.

### Exception Chaining & `else` / `finally`
* `try:` — keep the `try` block small so you only catch errors from the intended operation.
* `except LowLevelError as exc: raise DomainError(...) from exc` — preserves `__cause__` for debugging and logging.
* `else:` — runs **only** if `try` succeeded without raising (keeps post-parse validation out of `try`).
* `finally:` — **always** runs (success or failure) to release locks, close handles, or emit audit events.
* Note on custom exceptions & `bool`: `class MyError(Exception): pass` is the minimal pattern for domain exceptions (already scaffolded in `settlement_decoder.py`), and remember `isinstance(True, int)` is `True` in Python!

```python
class PacketDecodeError(Exception):
    pass

def parse_telemetry_packet(raw: str, audit_log: list[str]) -> dict[str, object]:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise PacketDecodeError("Malformed telemetry JSON") from exc
    else:
        audit_log.append("DECODED")
        return data
    finally:
        audit_log.append("CLOSED")
```

### Rules & Contract (`settlement_decoder.py`)
`SettlementError`, `PayloadDecodeError`, and `InvalidAmountError` are already defined in `settlement_decoder.py`. Implement `decode_settlement(raw_json, audit_log)` with these exact rules (note the audit strings are `"OK"` and `"RELEASED"`, not `"DECODED"` / `"CLOSED"`):
1. Parse `raw_json` with `json.loads(raw_json)` inside `try:`; catch `json.JSONDecodeError as exc` and `raise PayloadDecodeError(...) from exc`.
2. In `else:`:
   * Verify `isinstance(parsed, dict)` and `"tx_id"` is a non-blank `str` (`isinstance(tx_id, str) and tx_id.strip()`); otherwise raise `PayloadDecodeError`.
   * Verify `"amount_cents"` is a strictly positive `int` and **not** a `bool` (`not isinstance(amount, bool) and isinstance(amount, int) and amount > 0`); otherwise raise `InvalidAmountError`.
   * Append **`"OK"`** to `audit_log` and return `{"tx_id": tx_id.strip(), "amount_cents": amount}`.
3. In `finally:`, **always** append **`"RELEASED"`** to `audit_log` (on both success and failure).
