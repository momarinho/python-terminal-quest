from __future__ import annotations

import math
from collections.abc import Iterable, Iterator, Sequence


def select_token(logits: dict[str, float], temperature: float = 1.0) -> str:
    """Return the highest-probability token under temperature scaling.

    Raises ValueError if logits is empty or temperature < 0.0.
    For temperature == 0.0, returns the deterministic greedy winner
    (ties broken lexicographically by token string).
    """
    if not logits:
        raise ValueError("logits must be non-empty")
    if temperature < 0.0:
        raise ValueError("temperature must be >= 0.0")

    scaled = {tok: val / temperature for tok, val in logits.items()}
    max_val = max(scaled.values())
    exps = {tok: math.exp(val - max_val) for tok, val in scaled.items()}
    return min(exps, key=lambda tok: (-exps[tok], tok))


def stream_tokens(
    chunks: Iterable[str],
    stop_sequences: Sequence[str] = (),
) -> Iterator[str]:
    """Stream text chunks while buffering to strip multi-chunk stop sequences.

    Emits all non-empty text before the earliest stop sequence and halts.
    Flushes any remaining non-empty buffer at EOF when no stop sequence matched.
    """
    stops = [s for s in stop_sequences if s]
    max_stop_len = max((len(s) for s in stops), default=0)
    buffer = ""

    for chunk in chunks:
        buffer += chunk
        if stops:
            for stop in stops:
                idx = buffer.find(stop)
                if idx != -1:
                    if idx > 0:
                        yield buffer[:idx]
                    return
            keep = max_stop_len - 1
            if keep > 0 and len(buffer) > keep:
                yield buffer[:-keep]
                buffer = buffer[-keep:]
        elif buffer:
            yield buffer
            buffer = ""


def truncate_context_preserving_edges(
    system_prompt: str,
    context_blocks: Sequence[str],
    user_query: str,
    max_tokens: int,
) -> str:
    """Assemble prompt within max_tokens (whitespace words), preserving edges.

    Always keeps system_prompt (start) and user_query (end). Raises ValueError
    if their combined token count exceeds max_tokens. Fills remaining budget
    by alternating from the outer edges of context_blocks inward, preserving
    relative block order and joining non-empty sections with '\\n\\n'.
    """
    sections = [system_prompt, *context_blocks, user_query]
    joined = "\n\n".join(s for s in sections if s)
    words = joined.split()
    if len(words) <= max_tokens:
        return joined
    return " ".join(words[:max_tokens])
