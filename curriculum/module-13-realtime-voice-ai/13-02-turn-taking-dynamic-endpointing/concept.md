# Turn-Taking & Dynamic Endpointing State Machine

Naive voice bots use a fixed silence timer (e.g., 500 ms of VAD silence = end of turn). In real conversations, fixed silence timers fail in two opposite ways:
1. **Too slow on crisp answers:** When a caller says *"Yes, cancel it."*, waiting 700 ms feels sluggish.
2. **Too fast on mid-thought pauses:** When a caller says *"My phone number is 415-555..."* or *"Let me check, um..."*, a 500 ms pause causes the bot to interrupt mid-entity.

Production voice agents use **dynamic semantic endpointing** paired with **backchannel filtering**.

## 1. Silence-Only vs. Semantic Hybrid Endpointing

* **`EndpointMode.SILENCE_ONLY`:** Commits a turn strictly when silence reaches `base_silence_ms` (default `500` ms). Useful as a baseline, but cannot adapt to thinking pauses or crisp completions.
* **`EndpointMode.SEMANTIC_HYBRID`:** Combines VAD silence with:
  1. **Model End-of-Turn (`eot_prob`):** When `eot_prob >= semantic_eot_threshold` (default `0.82`) and the utterance is complete, the timeout shrinks to `semantic_fast_silence_ms` (default `220` ms).
  2. **Thinking-Pause Extension (`thinking_pause_ms`, default `1200` ms):** Trailing hesitation/conjunction words (`um`, `uh`, `erm`, `like`, `so`, `and`, `wait`) extend the silence window so the caller can finish their thought.
  3. **Incomplete-Entity Extension (`incomplete_entity_ms`, default `1600` ms):** Partial phone numbers (1–9 digits or trailing `-`) or incomplete emails (`@` or trailing `at`/`dot` without `local@domain.tld`) extend the timeout further. Even a high `eot_prob` must NOT trigger early commit while an entity is incomplete.

## 2. Backchannel Filtering

Short acknowledgments like `"mm-hmm"`, `"yeah"`, `"uh-huh"`, `"okay"`, or `"right"` are **backchannels**, not full turns. If the user only uttered backchannel tokens and then went silent for `base_silence_ms`, `TurnTakingEngine` must discard the buffer and emit `action="IGNORE_BACKCHANNEL"` (`reason="backchannel_filtered"`) instead of triggering an LLM generation.

## 3. Contract Summary (`turn_taking.py`)

* `TurnState`: `LISTENING`, `SPEAKING`, `THINKING_PAUSE`, `COMMITTED`
* `EndpointMode`: `SILENCE_ONLY`, `SEMANTIC_HYBRID`
* `AudioFrame(timestamp_ms, vad_speech, transcript="", is_final=False, eot_prob=0.0)`
* `EndpointConfig(base_silence_ms=500, thinking_pause_ms=1200, incomplete_entity_ms=1600, semantic_eot_threshold=0.82, semantic_fast_silence_ms=220, backchannel_words=...)`
* `TurnDecision(state, action, effective_timeout_ms, committed_transcript=None, reason="")`
  * `action` values: `"CONTINUE_LISTENING"`, `"WAIT_LONGER"`, `"IGNORE_BACKCHANNEL"`, `"COMMIT_TURN"`
* Helpers: `is_backchannel(transcript, config)` and `classify_incomplete_pause(transcript) -> str | None` (`"incomplete_entity"`, `"thinking_pause"`, or `None`).
* `TurnTakingEngine(config=None, mode=EndpointMode.SEMANTIC_HYBRID)` with `process_frame(frame)` and `reset()`.
