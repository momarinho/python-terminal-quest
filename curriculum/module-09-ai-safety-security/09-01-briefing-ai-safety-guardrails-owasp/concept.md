# Briefing: LLM Guardrails, Prompt Injection, Poisoning, Watermarking & OWASP Top 10

Enterprise AI systems fail when teams treat LLM prompts as security boundaries or expose backend APIs to untrusted model-generated arguments. In this module, you will build deterministic defense-in-depth across the full AI & API trust stack.

## 1. FDE Framing: "Model Asks, Host Decides"

Unlike SQL injection—where a strict grammar and prepared statements guarantee code/data separation—LLMs process system instructions, user messages, and retrieved tool/RAG outputs in one **flat token stream**. You cannot make a prompt 100% unhackable; instead, you must **assume the model can be tricked and cap blast radius in code**:

- **Zero unvalidated tool calls**: Every tool payload must pass strict schema validation (`ConfigDict(extra="forbid")`, bounded lengths/types) before reaching handlers.
- **Tenant & identity isolation**: Authorization must derive exclusively from server-side `CallerContext` / verified auth tokens, never from model-supplied `tenant_id` arguments (**Confused Deputy** defense).
- **Egress & filesystem confinement**: Outbound fetches must resolve DNS and block loopback, RFC 1918, link-local (`169.254.169.254`), and IPv4-mapped IPv6 (`::ffff:`) targets across every redirect hop; file reads must resolve symlinks strictly inside an allowed root.
- **Irreversible action gating & auditability**: Destructive/external side effects require explicit out-of-band approval, and every guardrail block, tool call, and fetched source must be logged.

## 2. LLM Guardrails, Prompt Injection & Jailbreaking

- **Direct Prompt Injection & Jailbreaking**: Adversarial user inputs attempt to override system instructions (`"ignore previous instructions"`), force unsafe roleplay, or bypass naive keyword filters using Base64, homoglyphs, or zero-width Unicode obfuscation (`\u200b`, `\ufeff`).
- **Indirect Prompt Injection (`LLM01` / `ASI01` / `ASI06`)**: Malicious instructions hidden inside fetched web pages, emails, or RAG documents hijack the model into exfiltrating secrets or invoking unintended tools.
- **Layered Guardrails**: Combine fast deterministic pre-LLM (input) and post-LLM (output) gates—normalization (stripping zero-width chars), injection pattern detection, token/length budget enforcement, PII redaction (emails, SSNs, phone numbers, API keys), and `<untrusted_data>` spotlighting delimiters—with strict backend code gates. Always account for latency and false-positive budgets.

## 3. Data Poisoning, Provenance & Watermarking (`LLM05`)

- **Data & Knowledge-Base Poisoning**: Attackers corrupt training sets or RAG knowledge bases via label flips, poisoned web sources, or sleeper backdoors (rare trigger tokens that force attacker-controlled behavior while standard evaluations pass). Empirical research shows roughly **250 poisoned documents** can implant backdoors across 600M–13B parameter models regardless of total dataset size.
- **Ingestion Governance**: Treat your RAG knowledge base like production code—track **SHA-256 content hashes** to detect dataset drift, verify **HMAC provenance signatures**, deduplicate near-identical payloads, and filter anomalous outliers/trigger tokens before indexing.
- **Watermarking & Provenance**: Embed verifiable cryptographic provenance envelopes or structural/zero-width watermarks in generated outputs so downstream consumers can authenticate origin and integrity.

## 4. OWASP API & LLM Top 10 Essentials

- **API1 (BOLA / IDOR)**: Verify `tenant_id` and `owner_id` on every primary and secondary route (e.g., `/export`). Return HTTP `404` on unauthorized lookups so attackers cannot enumerate valid IDs.
- **API3 (BOPLA / Mass Assignment)**: Lock Pydantic request models with `ConfigDict(extra="forbid")` and serialize through explicit public response DTOs.
- **API7 (SSRF)**: Reject embedded URL credentials (`user:pass@host`), resolve DNS, unwrap `ipv4_mapped` (`::ffff:169.254.169.254`), block non-public IPs, and re-validate every `302` redirect hop.
- **Auth & Confinement**: Hash secrets with `hashlib.scrypt` + per-record CSPRNG salts, compare with `hmac.compare_digest`, and run a dummy `scrypt` verification on unknown users to preserve timing parity. Reject null bytes and symlinks outside `base_root` via `Path.resolve().is_relative_to(base_root)`.

## Recommended FDE Reading

- [OWASP Top 10 for LLM Applications 2026](https://genai.owasp.org/top-10-for-llm-applications-2026/)
- [OWASP Top 10 for Agentic Applications 2026](https://genai.owasp.org/top-10-for-agentic-applications-2026/)
- [How do LLM guardrails work?](https://outcomeschool.com/blog/how-do-llm-guardrails-work)
- [What is Prompt Injection in LLMs and How Do We Defend Against It?](https://outcomeschool.com/blog/prompt-injection-in-llms)
- [What is data poisoning in AI?](https://outcomeschool.com/blog/data-poisoning)
- [MCP Security Best Practices (2026-07-28)](https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices)
