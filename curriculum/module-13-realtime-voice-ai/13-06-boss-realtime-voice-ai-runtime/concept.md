# Boss: End-to-End Real-Time Voice AI Agent Runtime & Simulated Caller Eval Suite

In this capstone, you will assemble a complete, deterministic **Real-Time Voice AI Agent Runtime** across `audio_duplex.py` and `voice_agent.py`, then validate it against an automated simulated-caller eval suite.

## Architecture Overview

1. **`audio_duplex.py` (`DuplexAudioController`)**:
   * **Turn-Taking & Dynamic Endpointing:** Tracks `LISTENING`, `SPEAKING`, `THINKING_PAUSE`, and `COMMITTED`. Filters backchannels (`"mm-hmm"`, `"yeah"`, `"uh-huh"`, `"okay"`, `"right"`), extends silence timeouts for incomplete phone numbers/emails (`1600` ms) and trailing hesitation words (`1200` ms), and fast-commits when `eot_prob >= 0.82` (`220` ms).
   * **Barge-In & Memory Truncation:** When assistant playback is active, ignores low-confidence noise (`vad_confidence < 0.65`), backchannels, or short spikes (`speech_duration_ms < 220`). On a confirmed barge-in, stops playback and truncates the latest assistant `ConversationMessage` strictly to words with `start_ms < played_ms`, setting `truncated=True` and `spoken_ms=played_ms`.

2. **`voice_agent.py` (`VoiceAgentRuntime` & `run_boss_eval_suite`)**:
   * **Telephony Controls:** Routes `"AMD_RESULT"` (`HANGUP_VOICEMAIL` / `LEAVE_VOICEMAIL` / `CONTINUE_HUMAN`), `"DTMF_DIGIT"` (collects digits until `"#"` or `expected_length`, setting `verified_dtmf`), language switching (`"es"`, `"pt"`, `"en"`), and `"WARM_TRANSFER"` when the caller asks for a human/agent/transfer.
   * **Streaming TTS & TTFA Budget (`<= 800` ms):** Applies `pronunciation_dict` (case-insensitive whole-word replacement), chunks streamed LLM tokens into TTS sentences (`min_chunk_chars=12`), leverages speculative partial matches (`effective_llm_ttft_ms = 0`), and prepends a filler phrase when `tool_latency_ms > filler_threshold_ms` (`350` ms) so `ttfa_ms = asr_final_ms + tts_ttfb_ms`.
   * **Unit Economics & Eval Suite:** Computes `total_cost_usd` using `Decimal` (`ROUND_HALF_UP` to `0.0001`) from `CostRateCard`, and runs `run_boss_eval_suite()` verifying `final_status`, `language`, and `max_ttfa_ms_observed <= max_ttfa_ms`.
