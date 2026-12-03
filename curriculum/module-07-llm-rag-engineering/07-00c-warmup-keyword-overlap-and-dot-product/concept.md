## Beginner Warm-Up 3: Keyword Overlap & Vector Dot Product

Hybrid RAG combines **lexical keyword recall** (using `set` intersection `&`) with **vector similarity** (dot product over aligned float lists via `zip(..., strict=True)`):

```python
import re

def tag_recall(wanted: str, candidate: str) -> float:
    w_set = set(re.findall(r"[a-z0-9]+", wanted.lower()))
    c_set = set(re.findall(r"[a-z0-9]+", candidate.lower()))
    return len(w_set & c_set) / len(w_set) if w_set else 0.0

def weighted_sum(weights: list[float], scores: list[float]) -> float:
    return sum(w * s for w, s in zip(weights, scores, strict=True))
```

### Challenge
Open `warmup.py` and implement `keyword_overlap(query, doc)` (fraction of unique alphanumeric lowercase query words present in `doc`, `0.0` if empty) and `dot_product(a, b)` (`sum(x * y)`).
