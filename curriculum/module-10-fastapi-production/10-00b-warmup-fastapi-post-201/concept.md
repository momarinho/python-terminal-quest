## Beginner Warm-Up 2: `POST` Bodies & `status_code=201`

Pair `@app.post(..., status_code=201)` with a Pydantic `BaseModel` request body for automatic JSON validation (`422` on invalid input) and proper `201 Created` semantics:

```python
class TagPayload(BaseModel):
    label: str

@app.post("/tags", status_code=201)
def create_tag(payload: TagPayload) -> dict[str, str]:
    return {"label": payload.label.strip()}
```

### Challenge
Open `warmup.py`, update `@app.post("/notes", status_code=201)`, and return `{"title": payload.title.strip()}` from `create_note`.
