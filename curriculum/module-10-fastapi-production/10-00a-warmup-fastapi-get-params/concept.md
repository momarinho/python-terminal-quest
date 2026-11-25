## Beginner Warm-Up 1: FastAPI `GET` Routes & Params

FastAPI converts path segments (`/books/{book_id}`) and query parameters (`?fmt=pdf`) automatically based on your Python type annotations:

```python
@app.get("/ping")
def ping() -> dict[str, str]:
    return {"pong": "true"}

@app.get("/books/{book_id}")
def read_book(book_id: int, fmt: str = "json") -> dict[str, object]:
    return {"book_id": book_id, "fmt": fmt}
```

### Challenge
Open `warmup.py` and complete:
* `GET /health` -> `{"status": "ok"}`
* `GET /items/{item_id}` (with `tag: str = "default"`) -> `{"item_id": item_id, "tag": tag}`
