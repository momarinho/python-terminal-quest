## Beginner Warm-Up 1: `async def`, `await` & `asyncio.run`

An `async def` function returns a coroutine object until awaited inside another coroutine or launched from synchronous code via `asyncio.run(...)`:

```python
import asyncio

async def greet_async(name: str) -> str:
    await asyncio.sleep(0)
    return f"hi:{name}"

def run_greet(name: str) -> str:
    return asyncio.run(greet_async(name))
```

### Challenge
Open `warmup.py` and complete:
* `double_async(x)` -> `await asyncio.sleep(0)` then return `x * 2`
* `run_double(x)` -> execute `double_async(x)` from synchronous code using `asyncio.run`
