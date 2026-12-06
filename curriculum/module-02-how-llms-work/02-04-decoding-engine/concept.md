# LLM Decoding: Greedy, Beam Search, Temperature, Top-K, Top-P & Logprobs

An LLM's forward pass outputs raw **logits** over the entire vocabulary. **Decoding** turns those logits into a sequence of tokens—and controls the trade-off between determinism, diversity, and confidence telemetry.

---

## 1. Temperature & Logprobs

Given raw logits $z_i$ and `temperature` $T$:
- **Greedy limit ($T = 0.0$):** Select the single highest-logit token (ties broken lexicographically by token string). Its logprob is `0.0` and all other tokens receive `float("-inf")`.
- **Softened/Sharpened ($T > 0.0$):** Compute `scaled = z_i / T`, subtract $\max(\text{scaled})$ for numerical stability, and return normalized log-probabilities:
  $$\log P(i) = (z_i / T - m) - \log \sum_j \exp(z_j / T - m)$$

---

## 2. Top-K & Top-P (Nucleus) Filtering

In `filter_top_k_top_p(logits, *, temperature=1.0, top_k=None, top_p=None)`:
1. Validate `logits` is non-empty, `temperature > 0.0`, `top_k is None or top_k >= 1`, and `top_p is None or 0.0 < top_p <= 1.0` (else `ValueError`).
2. Convert logits to probabilities at `temperature` and sort by `(-prob, token)`.
3. If `top_k` is set, keep only the top `top_k` tokens.
4. If `top_p` is set, accumulate probabilities in descending order, keeping tokens until `cumulative >= top_p` (always keeping at least the top-1 token, and including the token that crosses `top_p`).
5. Renormalize the kept probabilities to sum to `1.0`.

---

## 3. Generation, Stop Tokens, Logprob Confidence & Beam Search

- **`sample_next_token(...) -> tuple[str, float]`**: Uses `temperature == 0.0` for greedy selection (`(tok, 0.0)`), or samples from `filter_top_k_top_p` using `rng` (default `random.Random(0)`) returning `(tok, math.log(prob))`.
- **`generate_greedy_or_sampled(...) -> GenerationResult`**: Runs up to `max_tokens >= 1`. When a sampled token is in `stop_tokens`, halt immediately **without** appending the stop token and set `stop_reason="stop_token"` (otherwise `"max_tokens"`). Compute `text = "".join(tokens)`, `cumulative_logprob`, `avg_logprob` (`0.0` if empty), and `confidence = math.exp(avg_logprob)` (`0.0` if empty).
- **`beam_search(prompt_tokens, next_logits_fn, *, beam_width, max_tokens, stop_tokens=()) -> list[BeamCandidate]`**: Maintains the top `beam_width >= 1` beams ranked by `(-cumulative_logprob, tuple(tokens), not finished)` using `temperature=1.0` logprobs. Stop tokens mark a beam `finished=True` without appending the stop token.
