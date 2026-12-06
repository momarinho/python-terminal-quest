import math

import pytest
from attention_context import (
    ContextDocument,
    cosine_similarity,
    order_context_lost_in_middle,
    scaled_dot_product_attention,
)


def test_cosine_similarity_and_validation() -> None:
    assert cosine_similarity([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert cosine_similarity([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)
    assert cosine_similarity([0.0, 0.0], [1.0, 2.0]) == 0.0

    with pytest.raises(ValueError):
        cosine_similarity([], [])
    with pytest.raises(ValueError):
        cosine_similarity([1.0], [1.0, 2.0])


def test_scaled_dot_product_attention_with_causal_mask() -> None:
    query = [1.0, 0.0]
    keys = [[1.0, 0.0], [0.0, 1.0], [10.0, 0.0]]
    values = [[1.0, 0.0], [0.0, 1.0], [9.0, 9.0]]

    weights, context = scaled_dot_product_attention(
        query, keys, values, causal_mask=[True, True, False]
    )
    assert weights[2] == 0.0
    assert sum(weights) == pytest.approx(1.0)
    expected_w0 = math.exp(1.0 / math.sqrt(2.0)) / (math.exp(1.0 / math.sqrt(2.0)) + 1.0)
    assert weights[0] == pytest.approx(expected_w0)
    assert context[0] == pytest.approx(expected_w0)
    assert context[1] == pytest.approx(1.0 - expected_w0)


def test_scaled_dot_product_attention_all_masked_raises() -> None:
    with pytest.raises(ValueError):
        scaled_dot_product_attention([1.0], [[1.0]], [[1.0]], causal_mask=[False])


def test_order_context_lost_in_middle() -> None:
    docs = [
        ContextDocument("d5", "lowest", 0.1),
        ContextDocument("d2", "second", 0.8),
        ContextDocument("d4", "fourth", 0.3),
        ContextDocument("d1", "best", 0.95),
        ContextDocument("d3", "third", 0.6),
    ]
    ordered = order_context_lost_in_middle(docs)
    assert [d.doc_id for d in ordered] == ["d1", "d3", "d5", "d4", "d2"]
