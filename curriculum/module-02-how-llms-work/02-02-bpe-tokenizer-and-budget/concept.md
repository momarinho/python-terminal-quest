# Byte Pair Encoding (BPE) & Token Budgets

LLMs do not read raw characters or whole English words—they read **subword tokens** produced by algorithms like **Byte Pair Encoding (BPE)**. Common words stay intact (`"token"`), rare words split into reusable pieces (`"token"`, `"ization"`), and unknown strings never collapse into a single `<unk>` blob.

---

## 1. How BPE Training Works

1. **Pre-tokenization:** Split the training corpus on whitespace (`corpus.split()`). Represent each word as a tuple of individual characters followed by an end-of-word marker `"</w>"` (for example, `"low"` becomes `("l", "o", "w", "</w>")`).
2. **Initial Vocabulary:** Reserve ID `0` for `"<unk>"`, then assign sequential IDs (`1, 2, ...`) to all unique base symbols sorted lexicographically.
3. **Iterative Merging:** Until `len(vocab) == vocab_size` (or no adjacent pairs remain):
   - Count every adjacent symbol pair `(a, b)` across all words, weighted by each word's frequency in the corpus.
   - Select the highest-frequency pair, breaking ties deterministically by **lexicographically smallest `(a, b)`**.
   - Merge every occurrence of `(a, b)` into `a + b`, record `(a, b)` in `merges`, and add `a + b` to `vocab` with the next integer ID.

---

## 2. Encoding, Decoding & Token-Budget Contracts

In `tokenizer.py`, implement the following public API:

- **`ContextBudgetError(ValueError)`**: Raised when `strict=True` and `prompt_tokens + max_completion_tokens > max_context_tokens`.
- **`BudgetEstimate` (frozen dataclass)**:
  - `prompt_tokens: int`
  - `max_completion_tokens: int`
  - `total_reserved_tokens: int` (`prompt_tokens + max_completion_tokens`)
  - `remaining_tokens: int` (`max_context_tokens - total_reserved_tokens`)
  - `fits: bool` (`remaining_tokens >= 0`)
- **`BPETokenizer`**:
  - `train(cls, corpus: str, vocab_size: int) -> BPETokenizer`: Raises `ValueError` if `vocab_size` is smaller than the initial vocabulary size (including `"<unk>"`).
  - `encode(self, text: str) -> list[int]`: Returns `[]` for blank text; splits on whitespace, appends `"</w>"`, applies `self.merges` in learned order, and maps unknown symbols to `self.unk_id` (`0`).
  - `decode(self, token_ids: list[int]) -> str`: Maps IDs back to symbols (unknown IDs -> `"<unk>"`), joins them, replaces `"</w>"` with `" "`, and strips trailing whitespace.
  - `count_tokens(self, text: str) -> int`: Returns `len(self.encode(text))`.
- **`estimate_token_budget(tokenizer, prompt, max_completion_tokens, max_context_tokens, *, strict=False) -> BudgetEstimate`**:
  - Raises `ValueError` if `max_context_tokens <= 0` or `max_completion_tokens < 0`.
  - Raises `ContextBudgetError` when `strict=True` and `not fits`.
