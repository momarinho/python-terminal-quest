## Beginner Warm-Up 3: Async Timeouts (`asyncio.wait_for`)

Production async services bound every external `await` so a stalled peer cannot hang the worker forever:

```python
import asyncio
from collections.abc import Awaitable

async def read_with_deadline(task: Awaitable[int], seconds: float) -> int:
    try:
        return await asyncio.wait_for(task, timeout=seconds)
    except TimeoutError:
        return -1
```

*(Note: Python 3.11+ aliases `asyncio.TimeoutError` to built-in `TimeoutError`, and in `07-03` you will upgrade from `wait_for(...)` to block-scoped `async with asyncio.timeout(seconds):`.)*

### Challenge
Open `warmup.py` and implement `with_timeout(coro, timeout_sec)` returning the awaited result or `"TIMEOUT"` if `TimeoutError` occurs.
