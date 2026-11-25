## Beginner Warm-Up 3: `Depends()` & `HTTPException(404)`

`Annotated[Type, Depends(provider_fn)]` tells FastAPI to call `provider_fn()` and inject its result—and tests can swap providers cleanly with `app.dependency_overrides[provider_fn] = lambda: fake_store`:

```python
from typing import Annotated
from fastapi import Depends, HTTPException

@app.get("/flags/{flag_name}")
def get_flag(
    flag_name: str,
    flags: Annotated[dict[str, bool], Depends(get_flag_store)],
) -> dict[str, object]:
    enabled = flags.get(flag_name)
    if enabled is None:
        raise HTTPException(status_code=404, detail="Flag not found")
    return {"flag": flag_name, "enabled": enabled}

# In tests, override dependencies cleanly without touching route code:
app.dependency_overrides[get_flag_store] = lambda: {"dark_mode": True}
try:
    ...  # run TestClient(app) assertions against fake store
finally:
    app.dependency_overrides.clear()
```

### Challenge
Open `warmup.py` and implement `get_user(username, users)` using the injected `users` dict, raising `HTTPException(status_code=404, ...)` when missing or returning `{"username": username, "role": role}`.
