# Real-Time Voice AI & Telephony Architecture

Building a production voice agent is fundamentally different from building a text chatbot. In text chat, users tolerate 2–4 seconds of latency, never talk over the assistant mid-sentence, and never trigger acoustic echo or cellular packet loss. In real-time voice, **sub-second turn latency**, **full-duplex interruption handling**, and **telephony reliability** define whether a call feels natural or unusable.

## 1. Cascaded (`ASR -> LLM -> TTS`) vs. Speech-to-Speech (`S2S`)

| Dimension | Cascaded (`ASR -> LLM -> TTS`) | End-to-End Speech-to-Speech (`S2S`) |
| --- | --- | --- |
| **Data flow** | Audio -> Transcript -> Text Tokens -> Synthesized Audio | Audio tokens -> Audio tokens directly |
| **Latency floor** | Sum of streaming ASR + LLM TTFT + TTS TTFB | Single-model forward pass (lowest theoretical floor) |
| **Auditability & PII** | Full intermediate text for redaction, guardrails, and logs | Requires post-hoc or parallel transcription |
| **Control & Tooling** | Deterministic tool gating, pronunciation dicts, keyword boosting | Harder to enforce strict lexical/pronunciation rules |
| **Prosody & Emotion** | Depends on TTS tags/SSML and LLM punctuation | Captures tone, hesitation, and non-verbal cues natively |

**FDE Rule of Thumb:** Enterprise regulated workflows (healthcare, fintech, support) overwhelmingly start with **cascaded streaming pipelines** because they need deterministic tool calls, ASR keyword boosting for domain jargon, custom pronunciation dictionaries, and strict compliance logs.

## 2. Half-Duplex vs. Full-Duplex & Audio Transport (`WebRTC` vs. `WebSocket`)

* **Half-Duplex (Walkie-Talkie):** Only one party speaks at a time; the mic is muted while the bot plays audio. Feels robotic and cannot handle natural interruptions ("Wait, I meant Tuesday").
* **Full-Duplex:** Bidirectional audio flows continuously. Both parties can speak simultaneously, requiring **Acoustic Echo Cancellation (AEC)** so the agent does not interrupt itself on its own speaker output, plus **barge-in** logic to stop playback when the human truly interrupts.
* **WebRTC (Client <-> Edge):** Built on **UDP/SRTP** with ICE/NAT traversal, adaptive **jitter buffers**, **Packet Loss Concealment (PLC)**, and browser-native AEC. If a packet drops on 4G, WebRTC conceals or skips the stale 20ms frame rather than stalling the entire stream.
* **WebSocket (Server <-> Server / Telephony Media Streams):** Runs over **TCP**. Ideal for backend-to-backend hops (e.g., Twilio/Telnyx Media Streams -> your Python orchestrator) on low-loss datacenter links, but suffers from **TCP head-of-line blocking** on lossy last-mile client networks.

## 3. Telephony Protocols: `SIP`, `RTP`, and `DTMF`

* **SIP (Session Initiation Protocol):** Control-plane signaling (`INVITE`, `180 Ringing`, `200 OK`, `ACK`, `BYE`, `REFER`). Negotiates codecs (e.g., G.711 mu-law at 8 kHz vs. Opus at 16–48 kHz) via SDP.
* **RTP (Real-time Transport Protocol):** Media-plane UDP packets carrying 20ms audio frames with sequence numbers and timestamps.
* **DTMF (Dual-Tone Multi-Frequency):** Keypad digits (`0–9`, `*`, `#`). Never rely solely on ASR for noisy PINs, credit card digits, or legacy IVR navigation—capture **RFC 2833** out-of-band DTMF events alongside speech.

## 4. Voicemail Detection (`AMD`) & Warm Human Transfer

* **Answering Machine Detection (AMD):** Outbound agents must distinguish a live human greeting (*"Hello?"*) from a carrier/voicemail greeting (*"You have reached 555... please leave a message after the tone"*). Production AMD combines greeting duration, speech cadence, and beep frequency detection before either leaving a concise message or hanging up cleanly.
* **Warm Human Transfer:** Never drop a frustrated caller into a cold transfer where they must repeat their name and issue. In a warm transfer (`SIP REFER` or conference bridge), the agent places the caller on brief hold, briefs the human specialist with a structured summary (intent, verified identity, actions already attempted), and bridges the call only after the human confirms readiness.

## 5. Scaling Stateful Voice Workers & Cost-Per-Minute

Unlike stateless REST APIs, a 10-minute voice call holds live state: audio ring buffers, VAD state, streaming ASR/TTS sockets, and turn memory.

* **Sticky routing & graceful drain:** Pin each call to a single worker with headroom for real-time audio processing; during deploys, mark draining workers unschedulable for *new* calls while letting active calls finish.
* **All-in Cost-Per-Minute:** Always model unit economics across all four layers:
  1. **Telephony / WebRTC** (SIP trunking + TURN relay per minute)
  2. **Streaming ASR** (per audio minute)
  3. **LLM Inference** (input context growth over multi-turn calls + output tokens)
  4. **Streaming TTS** (per character or audio minute)
