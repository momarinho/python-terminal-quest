## Beginner Warm-Up 2: Simple Idempotent Execution

When a client retries a request with the same `idempotency_key`, an idempotent handler executes the work **only once** and replays the cached outcome marked `replayed=True`:

```python
class OnceCache:
    def __init__(self) -> None:
        self._done: dict[str, str] = {}

    def run_once(self, key: str, item: str) -> tuple[str, bool]:
        if key in self._done:
            return (self._done[key], True)
        output = f"done:{item}"
        self._done[key] = output
        return (output, False)
```

### Challenge
Open `warmup.py` and implement `SimpleDeduplicator.process_once(event_id, value)` returning `("ok:<value>", False)` on first execution and replaying `(stored_result, True)` on duplicates.
