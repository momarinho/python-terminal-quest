## Beginner Warm-Up 2: `@field_validator` & Tagged Unions

Normalize string fields on ingestion using `@field_validator` (`@classmethod`) and dispatch discriminated models cleanly via `Literal` tags:

```python
from typing import Literal
from pydantic import BaseModel, field_validator

class CurrencyCode(BaseModel):
    code: str

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not cleaned:
            raise ValueError("code must not be blank")
        return cleaned

class StartJob(BaseModel):
    kind: Literal["start"]

class StopJob(BaseModel):
    kind: Literal["stop"]
    reason: str

def describe_job(job: StartJob | StopJob) -> str:
    return "starting" if job.kind == "start" else f"stopping:{job.reason}"
```

### Challenge
Open `warmup.py` and add `@field_validator("tag")` to `TagInput` (stripping, lowercasing, and rejecting blank strings with `ValueError`), then implement `format_action(event)` (`'pong'` or `'mail:<to>'`).
