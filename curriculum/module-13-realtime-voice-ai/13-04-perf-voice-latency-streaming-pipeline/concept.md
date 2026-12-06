# Voice-to-Voice Latency Budget & Streaming Pipeline

In human conversation, turn gaps average 200–300 ms. Once a voice agent's **Time-to-First-Audio (TTFA)** exceeds **800–1000 ms**, callers assume the line dropped and say *"Hello?"*—causing collisions with the bot's delayed reply.

## 1. The Latency Budget (`<= 800 ms` TTFA)

A naive turn waits sequentially for:
`ASR Finalize + Slow Tool Call + Full LLM Completion + Full TTS Synthesis`.
That easily hits 3,000–5,000 ms. Production pipelines hit `< 800 ms` TTFA using three levers:

1. **Incremental Sentence Chunking (`SentenceChunker`):**
   * Stream LLM tokens directly into a buffer and flush to TTS as soon as `buffer.rstrip()` ends with a sentence/clause boundary (`.`, `!`, `?`, `;`) AND `len(buffer.strip()) >= min_chunk_chars` (default `12`).
   * At end-of-stream, call `flush()` to emit any remaining text.
   * This lets TTS synthesize sentence 1 while the LLM is still decoding sentences 2 and 3.
2. **Speculative Pre-Generation:**
   * When a streaming ASR partial is highly stable (`speculative_transcript` matches `final_transcript` case-insensitively after `.strip()`), pre-warmed LLM tokens are already ready (`effective_llm_ttft_ms = 0`), cutting TTFA down to `asr_final_ms + tts_ttfb_ms`.
   * If the final transcript diverges, discard the speculative draft and fall back to normal `llm_ttft_ms`.
3. **Masking Slow Tool Calls with Fillers:**
   * If `tool_latency_ms > filler_threshold_ms` (default `350` ms), emit a short filler phrase (e.g., `"One moment while I check that for you."`) to TTS immediately before/while the tool runs.
   * Perceived TTFA becomes `asr_final_ms + tts_ttfb_ms` (with `used_filler=True`), keeping the caller engaged instead of leaving dead air.

## 2. Contract Summary (`voice_pipeline.py`)

* `LatencyBudget(max_ttfa_ms=800, filler_threshold_ms=350, filler_phrase="One moment while I check that for you.")`
* `SentenceChunker(min_chunk_chars=12)` with `push_token(token: str) -> list[str]` and `flush() -> str | None`
* `TurnSpec(asr_final_ms, llm_ttft_ms, tts_ttfb_ms, final_transcript, llm_tokens, tool_latency_ms=0, speculative_transcript=None)`
* `PipelineMetrics(ttfa_ms, speculative_hit, used_filler, tts_chunks, within_budget)`
* `StreamingVoicePipeline(budget=None).run_turn(turn_spec) -> PipelineMetrics`
