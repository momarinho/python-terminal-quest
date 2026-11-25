## Beginner Warm-Up 2: Cleaning LLM JSON Replies

LLMs frequently wrap JSON inside markdown fences (```` ```json ... ``` ````) or surrounding prose. Locate the outermost object/array delimiters before calling `json.loads`:

```python
import json

def parse_json_array(raw: str) -> list[object]:
    left = raw.find("[")
    right = raw.rfind("]")
    if left == -1 or right <= left:
        raise ValueError("No JSON array found")
    return list(json.loads(raw[left : right + 1]))
```

### Challenge
Open `warmup.py` and implement `parse_llm_json(raw)` to locate the first `{` and last `}`, raise `ValueError` if no `{...}` span exists, and return the parsed `dict[str, object]`.
