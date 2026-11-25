## Beginner Warm-Up 2: `asyncio.gather` Concurrency

Running awaits sequentially takes `N * delay`. `asyncio.gather(*aws)` schedules multiple awaitables concurrently and returns results in input order:

```python
import asyncio

async def ping_host(host: str) -> str:
    await asyncio.sleep(0)
    return f"ok:{host}"

async def ping_all_hosts(hosts: list[str]) -> list[str]:
    results = await asyncio.gather(*(ping_host(h) for h in hosts))
    return list(results)
```

*(In `07-03`, you will upgrade from `gather` to Python 3.11+ `asyncio.TaskGroup` for structured cancellation safety.)*

### Challenge
Open `warmup.py` and implement `fetch_tag(name)` (await `asyncio.sleep(0)` and return `name.upper()`) and `fetch_all_tags(names)` (run concurrently via `asyncio.gather`).
