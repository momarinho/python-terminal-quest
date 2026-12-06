from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class ContextDocument:
    """Retrieved document with a relevance score for context-window ordering."""

    doc_id: str
    content: str
    relevance_score: float


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    """Compute cosine similarity between two equal-length non-empty vectors.

    Raises ValueError if len(a) != len(b) or len(a) == 0.
    Returns 0.0 if either vector has zero L2 norm.
    """
    raise NotImplementedError("Implement cosine_similarity")


def scaled_dot_product_attention(
    query: Sequence[float],
    keys: Sequence[Sequence[float]],
    values: Sequence[Sequence[float]],
    *,
    causal_mask: Sequence[bool] | None = None,
) -> tuple[list[float], list[float]]:
    """Compute single-query scaled dot-product attention with optional causal mask.

    Returns (weights, context_vector).
    Raises ValueError on empty/mismatched dimensions or if all positions are masked out.
    """
    raise NotImplementedError("Implement scaled_dot_product_attention")


def order_context_lost_in_middle(
    docs: Sequence[ContextDocument],
) -> list[ContextDocument]:
    """Reorder documents to place highest-relevance items at the edges (start and end).

    Sorts by (-relevance_score, doc_id), then places even indices at the front
    and odd indices at the back (e.g. [d1, d2, d3, d4, d5] -> [d1, d3, d5, d4, d2]).
    """
    raise NotImplementedError("Implement order_context_lost_in_middle")
