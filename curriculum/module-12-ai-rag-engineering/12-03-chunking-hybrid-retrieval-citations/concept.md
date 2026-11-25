# Chunking, Hybrid Retrieval & Verified Grounding Citations

Naive fixed-character splitting cuts sentences in half and breaks semantic context. Dense embeddings alone also miss exact error codes (`HTTP_429`, `selectinload`), while lexical search alone misses synonyms.

## Three Pillars of Reliable RAG

1. **Overlapping Sentence Chunking (`chunker.py`):**
   - Split normalized text cleanly via `re.split(r"(?<=[.!?])\s+", text.strip())` (dropping empties).
   - Pack complete sentences into a chunk up to `max_chars`; when rolling over, step back via `overlap_sentences` (advancing index by `max(1, len(current) - overlap_sentences)` so forward progress is always guaranteed), and assign 0-indexed `chunk_id = f"{doc_id}:{idx}"`.
2. **Hybrid Scoring (`retriever.py`):** Combine vector cosine similarity (using the pre-provided `cosine_similarity` math helper in `retriever.py`) with normalized lexical keyword overlap (`alpha * cosine + (1 - alpha) * lexical`).
3. **Post-Generation Citation Verification (`grounding.py`):** Parse inline citations like `[doc-1:0]`:
   - Reject answers with zero valid citations or unknown `[fake-id]` tags.
   - Strip `[chunk_id]` tags from the prose first (`re.sub(r"\[[a-zA-Z0-9_.:-]+\]", " ", answer)`), then verify that `>= 4`-character non-stopword content tokens in the remaining answer appear in the cited chunks!

```python
import math

def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    denom = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / denom if denom > 0 else 0.0
```
