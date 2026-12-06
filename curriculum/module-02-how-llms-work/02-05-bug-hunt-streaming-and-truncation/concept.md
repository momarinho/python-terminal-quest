# Bug Hunt: Token Streaming & Prompt Truncation

Inspect `incident.log` and `streamer.py`. Three production bugs are breaking deterministic decoding, SSE token streaming, and long-context prompt assembly.

---

## Contracts to Restore

1. **`select_token(logits: dict[str, float], temperature: float = 1.0) -> str`**:
   - Raise `ValueError` if `logits` is empty or `temperature < 0.0`.
   - When `temperature == 0.0`, return the deterministic greedy winner (highest logit, ties broken lexicographically by token string) without dividing by zero.
   - When `temperature > 0.0`, return the highest-probability token under `logits / temperature` (ties broken lexicographically).

2. **`stream_tokens(chunks: Iterable[str], stop_sequences: Sequence[str] = ()) -> Iterator[str]`**:
   - Ignore empty strings in `stop_sequences`.
   - Buffer incoming chunks so multi-chunk stop sequences (such as `"<|end|>"` arriving as `["<", "|end", "|>"]`) are never leaked to the caller.
   - When a stop sequence is found in the buffer, yield any non-empty text *before* the earliest stop sequence and stop immediately.
   - Otherwise, yield guaranteed-safe prefixes while retaining only the trailing `max_stop_len - 1` characters (when `stop_sequences` is non-empty).
   - At EOF (when `chunks` ends with no stop sequence), **flush** any remaining non-empty buffer.

3. **`truncate_context_preserving_edges(system_prompt: str, context_blocks: Sequence[str], user_query: str, max_tokens: int) -> str`**:
   - Measure token counts using whitespace splitting (`len(text.split())`).
   - Always preserve `system_prompt` (start edge) and `user_query` (end edge). Raise `ValueError` if `len(system_prompt.split()) + len(user_query.split()) > max_tokens`.
   - Fill the remaining token budget from `context_blocks` by alternating from the outer edges inward (`left=0`, `right=len-1`, `left=1`, `right=len-2`, ...), keeping blocks that fit in the remaining budget and preserving their original relative order (`kept_left + kept_right`), joined with `"\n\n"`.
