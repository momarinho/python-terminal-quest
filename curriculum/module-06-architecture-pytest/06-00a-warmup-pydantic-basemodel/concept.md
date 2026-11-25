## Beginner Warm-Up 1: Pydantic v2 `BaseModel`

Pydantic v2 validates untyped dictionaries and JSON at runtime using declarative `Field(...)` constraints:

```python
from pydantic import BaseModel, Field

class UserAccount(BaseModel):
    username: str
    age: int = Field(ge=0, le=150)

def parse_account(payload: dict[str, object]) -> UserAccount:
    return UserAccount.model_validate(payload)

def export_account(acc: UserAccount) -> dict[str, object]:
    return acc.model_dump()
```

### Challenge
Open `warmup.py`:
1. Constrain `ServiceItem.port` to `1..65535` using `Field(ge=1, le=65535)`.
2. Implement `validate_service(raw)` using `ServiceItem.model_validate(...)`.
3. Implement `dump_service_dict(item)` using `.model_dump()`.
