from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class ContextDocument:
    """Retrieved document with a relevance score for context-window ordering."""

    doc_id: str
    content: str
    relevance_score: float


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    """Compute cosine similarity between two equal-length non-empty vectors."""
    if len(a) == 0 or len(a) != len(b):
        raise ValueError("Vectors must be non-empty and have equal length")

    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def scaled_dot_product_attention(
    query: Sequence[float],
    keys: Sequence[Sequence[float]],
    values: Sequence[Sequence[float]],
    *,
    causal_mask: Sequence[bool] | None = None,
) -> tuple[list[float], list[float]]:
    """Compute single-query scaled dot-product attention with optional causal mask."""
    if not keys or len(keys) != len(values):
        raise ValueError("keys and values must be non-empty and have equal length")
    d_k = len(query)
    if d_k == 0 or any(len(k) != d_k for k in keys):
        raise ValueError("query and all keys must have the same non-zero dimension")
    d_v = len(values[0])
    if d_v == 0 or any(len(v) != d_v for v in values):
        raise ValueError("all values must have the same non-zero dimension")

    if causal_mask is not None:
        if len(causal_mask) != len(keys):
            raise ValueError("causal_mask length must match keys length")
        if not any(causal_mask):
            raise ValueError("At least one key position must remain unmasked")
        mask = list(causal_mask)
    else:
        mask = [True] * len(keys)

    scale = math.sqrt(d_k)
    logits = [
        sum(q * k for q, k in zip(query, key, strict=True)) / scale
        for key in keys
    ]
    max_logit = max(score for score, allowed in zip(logits, mask, strict=True) if allowed)

    exps = [
        math.exp(score - max_logit) if allowed else 0.0
        for score, allowed in zip(logits, mask, strict=True)
    ]
    total_exp = sum(exps)
    weights = [val / total_exp for val in exps]

    context = [0.0] * d_v
    for weight, value in zip(weights, values, strict=True):
        if weight == 0.0:
            continue
        for j in range(d_v):
            context[j] += weight * value[j]

    return weights, context


def order_context_lost_in_middle(
    docs: Sequence[ContextDocument],
) -> list[ContextDocument]:
    """Reorder documents to place highest-relevance items at the edges (start and end)."""
    ranked = sorted(docs, key=lambda d: (-d.relevance_score, d.doc_id))
    front: list[ContextDocument] = []
    back: list[ContextDocument] = []
    for idx, doc in enumerate(ranked):
        if idx % 2 == 0:
            front.append(doc)
        else:
            back.append(doc)
    return front + list(reversed(back))
