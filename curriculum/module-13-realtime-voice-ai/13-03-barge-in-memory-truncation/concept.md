# Barge-In & Conversational Memory Truncation Engine

In full-duplex voice AI, callers naturally interrupt the assistant mid-sentence (*"Wait, stop—I already paid that invoice"*). If the agent keeps talking for two more seconds, or worse, leaves the **unspoken** remainder of its LLM response in conversation history, the LLM will hallucinate that the caller heard instructions that were never actually played over the phone.

## 1. Real Interruption vs. Cough, Noise & Backchannels

Not every VAD trigger during assistant playback is a real barge-in:
* **Low-confidence acoustic noise / cough (`vad_confidence < min_confidence`):** Ignore immediately (`action="IGNORE_NOISE"`, `reason="low_confidence_noise"`) without pausing playback.
* **Backchannel (`"mm-hmm"`, `"yeah"`, `"okay"`, `"uh-huh"`, `"right"`):** Even if sustained, a pure backchannel while the bot is speaking means *"keep going"*, so ignore without stopping playback (`action="IGNORE_NOISE"`, `reason="backchannel_during_playback"`).
* **Short unconfirmed burst (`speech_duration_ms < min_speech_ms` with `vad_confidence >= min_confidence`):** Could be the start of a real interruption or a brief throat-clear. Transition playback to `PAUSED_SUSPECT` (`action="DUCK_AND_WAIT"`, `reason="suspect_interruption"`).
  * If silence persists for `false_interruption_resume_ms` (default `400` ms), **recover** by returning `PLAYING` (`action="RESUME_PLAYBACK"`, `resume_playback=True`, `reason="false_interruption_recovered"`).
* **Confirmed real barge-in (`speech_duration_ms >= min_speech_ms`, `vad_confidence >= min_confidence`, not a backchannel):**
  * Immediately stop playback (`PlaybackState.STOPPED`, `stop_playback=True`, `action="BARGE_IN_STOP"`, `reason="confirmed_barge_in"`).
  * Truncate the active assistant turn in `memory` strictly to words actually played before `played_ms`.

## 2. Strict Spoken-Audio-Offset Truncation

Given word-level TTS alignments `WordTiming(word, start_ms, end_ms)` and `played_ms`:
* Keep every word where `word.start_ms < played_ms` (and if `played_ms <= 0`, keep `""`).
* Join kept words with `" "`.
* Update the active `ConversationTurn` in `memory` to `content=truncated_text`, `truncated=True`, `spoken_ms=played_ms`.

## 3. Contract Summary (`barge_in.py`)

* `PlaybackState`: `IDLE`, `PLAYING`, `PAUSED_SUSPECT`, `STOPPED`
* `WordTiming(word, start_ms, end_ms)`
* `ConversationTurn(role, content, truncated=False, spoken_ms=None)`
* `BargeInConfig(min_speech_ms=220, min_confidence=0.65, false_interruption_resume_ms=400, backchannel_words=...)`
* `InterruptionEvent(timestamp_ms, speech_duration_ms, vad_confidence, partial_transcript="", played_ms=0)`
* `BargeInResult(action, playback_state, stop_playback, resume_playback, truncated_text=None, reason="")`
* `truncate_to_spoken_offset(alignments, played_ms) -> str`
* `BargeInEngine` with `start_assistant_turn(full_text, alignments)`, `handle_interruption(event)`, `check_false_interruption_recovery(silence_since_suspect_ms)`, `finish_assistant_turn()`, and `memory`.
