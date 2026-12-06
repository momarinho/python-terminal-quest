# Voice Prompt, Telephony Controls & Automated Caller Evals

Voice agents fail in production for reasons that never appear in text chat: TTS mispronounces brand names (`"PyQuest"` -> *"pie-kwist"*), ASR mishears domain jargon, callers switch languages mid-call, noisy lines corrupt spoken PINs, outbound calls talk into voicemail, and unit economics silently blow up.

## 1. Voice Prompting & ASR/TTS Hygiene

* **Pronunciation Dictionaries (`apply_pronunciation_dict`):** Replace whole-word domain terms (case-insensitive `\bterm\b`) with phonetic/spoken forms before sending text to TTS.
* **Structured Confirmation (`format_digits_for_tts`, `format_date_for_tts`):** Never send raw `"4155"` or `"2026-03-05"` to TTS. Speak digits individually (`"four one five five"`) and ISO dates as `"March 5, 2026"` so callers can verify them unambiguously.
* **ASR Keyterm Boosting (`build_asr_keyterms`):** Deduplicate domain terms case-insensitively while preserving order and attach a `boost` weight (`{"term": ..., "boost": ...}`).

## 2. Telephony Controls (`TelephonyController`)

* **Language Switching (`detect_language_switch`):** Switch to `"es"`, `"en"`, or `"pt"` when explicit language cues appear (`"español"`/`"spanish"`, `"english"`/`"inglés"`, `"português"`/`"portuguese"`).
* **AMD (`"AMD_RESULT"`):** If `machine=True`, emit `"LEAVE_VOICEMAIL"` when `leave_voicemail=True` or `"HANGUP_VOICEMAIL"` otherwise; if `machine=False`, emit `"CONTINUE_HUMAN"`.
* **DTMF (`"DTMF_DIGIT"`):** Accumulate digits until `"#"` or `expected_length` (default `4`), then emit `"DTMF_COMPLETE"` with the collected digits (excluding `#`) and reset the buffer.
* **Warm Transfer (`"WARM_TRANSFER"`):** Emit `"WARM_TRANSFER"` targeting `queue` (default `"tier2"`) with a structured summary `"caller=<name>; intent=<intent>; verified=<bool>"`.

## 3. Unit Economics & Simulated Caller Evals

* **`CostRateCard` & `Decimal` Accounting:** Sum `telephony_per_min + asr_per_min + llm_per_min + tts_per_min` and scale `(duration_seconds / 60) * per_min_rate` quantized to `Decimal("0.0001")` (`ROUND_HALF_UP`).
* **`run_caller_evals`:** Execute `simulator_fn(scenario) -> (actual_language, actual_action, observed_latency_ms)` across `CallerScenario` cases, checking language, action, and `observed_latency_ms <= max_latency_ms`.
