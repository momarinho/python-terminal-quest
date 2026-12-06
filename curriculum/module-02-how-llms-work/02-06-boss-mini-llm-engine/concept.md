# Boss Fight: Offline Mini-LLM Decoding & Telemetry Engine

Combine every Module 2 building block into a single deterministic `OfflineMiniLLMEngine` in `engine.py`.

---

## Architecture & Contracts

1. **`ContextWindowExceededError(ValueError)`**: Raised when `prompt_tokens + config.max_completion_tokens > max_context_tokens`.
2. **`MiniTokenizer(vocab: dict[str, int])`**:
   - `UNK_TOKEN = "<unk>"` (defaults to ID `0` if not in `vocab`).
   - `encode(text)` splits on whitespace and maps each word to `vocab.get(word, unk_id)`.
   - `decode(token_ids)` maps IDs back to strings (unknown IDs -> `"<unk>"`) and joins with `" "`.
   - `count_tokens(text)` returns `len(self.encode(text))`.
3. **`OfflineMiniLLMEngine(tokenizer, logits_fn, *, max_context_tokens=128, confidence_threshold=0.5)`**:
   - Validate `max_context_tokens > 0` and `0.0 <= confidence_threshold <= 1.0` (`ValueError` otherwise).
   - **`build_prompt(system_prompt, chunks, user_query) -> tuple[str, list[str]]`**:
     - Sort `ContextChunk(chunk_id, text, relevance)` by `(-relevance, chunk_id)` and interleave from edges inward (even indices front, odd indices back).
     - Join non-empty `[system_prompt, *ordered_texts, user_query]` with `"\n\n"`.
     - Return `(prompt_text, ordered_chunk_ids)`.
   - **`generate(system_prompt, chunks, user_query, config: GenerationConfig) -> EngineResponse`**:
     - Validate `max_completion_tokens >= 1`, `temperature >= 0.0`, `top_k is None or top_k >= 1`, `top_p is None or 0.0 < top_p <= 1.0`.
     - Enforce `prompt_tokens + config.max_completion_tokens <= max_context_tokens` (else `ContextWindowExceededError`).
     - Decode up to `max_completion_tokens` steps using `random.Random(config.seed)`:
       - `temperature == 0.0`: greedy winner (`(-logit, tok)`), `logprob = 0.0`, `top_alternatives = [(winner, 0.0)]`.
       - `temperature > 0.0`: apply temperature, `top_k`, and `top_p` (nucleus), renormalize, sample via `rng.random()`, and record `top_alternatives` (top 2 `(token, logprob)` pairs).
       - Halt immediately without appending if the chosen token is in `stop_sequences`, or truncate at the earliest stop-sequence substring in `" ".join(generated_pieces)` (`stop_reason = "stop_sequence"`, else `"max_tokens"`).
     - Compute `avg_logprob` and `confidence = math.exp(avg_logprob)` (`0.0` if no tokens emitted), and `low_confidence = confidence < confidence_threshold`.
