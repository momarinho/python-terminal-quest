from __future__ import annotations

import math
from collections.abc import Iterable, Iterator, Sequence


def select_token(logits: dict[str, float], temperature: float = 1.0) -> str:
    """Return the highest-probability token under temperature scaling."""
    if not logits:
        raise ValueError("logits must be non-empty")
    if temperature < 0.0:
        raise ValueError("temperature must be >= 0.0")
    if temperature == 0.0:
        return min(logits, key=lambda tok: (-logits[tok], tok))

    scaled = {tok: val / temperature for tok, val in logits.items()}
    max_val = max(scaled.values())
    exps = {tok: math.exp(val - max_val) for tok, val in scaled.items()}
    return min(exps, key=lambda tok: (-exps[tok], tok))


def stream_tokens(
    chunks: Iterable[str],
    stop_sequences: Sequence[str] = (),
) -> Iterator[str]:
    """Stream text chunks while buffering to strip multi-chunk stop sequences."""
    stops = [s for s in stop_sequences if s]
    max_stop_len = max((len(s) for s in stops), default=0)
    buffer = ""

    for chunk in chunks:
        buffer += chunk
        if stops:
            earliest_idx: int | None = None
            for stop in stops:
                idx = buffer.find(stop)
                if idx != -1 and (earliest_idx is None or idx < earliest_idx):
                    earliest_idx = idx
            if earliest_idx is not None:
                if earliest_idx > 0:
                    yield buffer[:earliest_idx]
                return

            keep = max_stop_len - 1
            if keep > 0 and len(buffer) > keep:
                yield buffer[:-keep]
                buffer = buffer[-keep:]
            elif keep == 0 and buffer:
                yield buffer
                buffer = ""
        elif buffer:
            yield buffer
            buffer = ""

    if buffer:
        yield buffer


def truncate_context_preserving_edges(
    system_prompt: str,
    context_blocks: Sequence[str],
    user_query: str,
    max_tokens: int,
) -> str:
    """Assemble prompt within max_tokens (whitespace words), preserving edges."""
    sys_tokens = len(system_prompt.split())
    query_tokens = len(user_query.split())
    remaining = max_tokens - sys_tokens - query_tokens
    if remaining < 0:
        raise ValueError("max_tokens too small for system_prompt and user_query")

    kept_left: list[str] = []
    kept_right: list[str] = []
    left = 0
    right = len(context_blocks) - 1

    while left <= right:
        left_block = context_blocks[left]
        left_cost = len(left_block.split())
        if left_cost <= remaining:
            kept_left.append(left_block)
            remaining -= left_cost
        left += 1

        if left <= right:
            right_block = context_blocks[right]
            right_cost = len(right_block.split())
            if right_cost <= remaining:
                kept_right.append(right_block)
                remaining -= right_cost
            right -= 1

    ordered_sections = [
        section
        for section in [system_prompt, *kept_left, *reversed(kept_right), user_query]
        if section
    ]
    return "\n\n".join(ordered_sections)
