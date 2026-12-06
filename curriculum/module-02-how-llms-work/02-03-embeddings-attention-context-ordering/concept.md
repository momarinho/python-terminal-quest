# Embeddings, Scaled Dot-Product Attention & Context Ordering

Inside a Transformer, tokens become **dense vectors** (embeddings). Meaning is represented geometrically, and **self-attention** routes information between positions by comparing Query and Key vectors.

---

## 1. Cosine Similarity

Cosine similarity measures directional alignment between two non-empty vectors of equal length:

$$\text{cos}(a, b) = \frac{a \cdot b}{\|a\|_2 \|b\|_2}$$

- Raise `ValueError` if `len(a) != len(b)` or `len(a) == 0`.
- If either vector has zero L2 norm, return `0.0` rather than dividing by zero.

---

## 2. Scaled Dot-Product Attention

Given a `query` vector ($d_k$), a sequence of `keys` ($N \times d_k$), and `values` ($N \times d_v$):

1. Validate that `keys` and `values` are non-empty, `len(keys) == len(values)`, `len(query) > 0`, every key has length `len(query)`, and every value has the same non-zero length `d_v` (otherwise raise `ValueError`).
2. If `causal_mask` (`Sequence[bool] | None`) is provided, validate `len(causal_mask) == len(keys)` and that at least one position is `True` (otherwise raise `ValueError`). Masked (`False`) positions receive weight `0.0`.
3. Compute scaled logits $s_i = \frac{q \cdot k_i}{\sqrt{d_k}}$ for unmasked positions, apply **numerically stable softmax** (subtracting $\max s_i$ before `exp`), and return `(weights, context_vector)` where `context_vector` is the weighted sum $\sum_i w_i v_i$.

---

## 3. Lost-in-the-Middle Context Ordering

Because LLMs exhibit U-shaped recall (strongest at the **beginning** and **end** of the prompt), `order_context_lost_in_middle(docs)` mitigates mid-context degradation:

- Sort `ContextDocument(doc_id, content, relevance_score)` by `(-relevance_score, doc_id)`.
- Place documents from highest to lowest relevance alternating between the **front** and **back** of the output list: index `0` goes to the front, index `1` goes to the back, index `2` goes to the front, index `3` goes to the back, and so on (e.g., `[d1, d2, d3, d4, d5]` becomes `[d1, d3, d5, d4, d2]`).
