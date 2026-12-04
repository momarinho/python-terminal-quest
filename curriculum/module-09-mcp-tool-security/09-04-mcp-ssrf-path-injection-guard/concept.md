# Hardening MCP Tools: SSRF, Path Confinement & Indirect Prompt Injection

When an LLM invokes an HTTP fetch or file-reading MCP tool, a single missing boundary lets an attacker reach cloud metadata (`169.254.169.254`), escape the workspace via symlinks, or smuggle indirect prompt injections back into the model's context.

## FDE Framing: Layered Guardrails & Defense Hierarchy

- **Soft layers raise attacker effort; structural layers enforce safety**: Spotlighting delimiters (`<untrusted_data source="...">`) and regex/classifier guardrails help mark untrusted boundaries and catch known directives, **but they are not an authorization boundary alone**. Obfuscation (zero-width Unicode characters, control bytes, homoglyphs, encoding) can evade text filters, and every synchronous classifier guardrail adds TTFT/p95 latency and false-positive risk.
- **Lock the destinations & confine privileges**: Pair output sanitization with hard structural gates—DNS-verified SSRF IP blocking (preventing data exfiltration and metadata pivots), symlink-safe path confinement, `max_bytes` caps, and least-privilege tool scoping. For high-risk untrusted ingestion (e.g., arbitrary external email/web browsing alongside privileged tools), architectures escalate to the **Dual-LLM / CaMeL pattern** (a *Quarantined Reader* with zero tools summarizes untrusted text for a *Privileged Planner* that never reads raw untrusted content).
- **Pre-inference & RAG/KB poisoning parallel**: Untrusted external fetches and knowledge-base documents share the same integrity hazard as training/RAG poisoning (where even a small number of poisoned records or swapped expired domains can implant malicious triggers). Tracking source provenance, enforcing content bounds, and treating fetched context as untrusted data limits downstream blast radius.

## Behavioral Contract & Invariants (`tool_guards.py`)

### Types
- `SecurityGuardError(ValueError)`: raised for any SSRF, path confinement, symlink, extension, redirect, or `max_bytes` violation.
- `SafeHttpTarget(url: str, host: str, port: int, resolved_ips: tuple[str, ...])`.
- `SanitizedOutput(text: str, redacted_count: int, flags: tuple[str, ...])`.

### 1. Indirect Prompt Injection Sanitization (`sanitize_tool_output`)
- Signature: `sanitize_tool_output(raw_text: str, *, source: str = "external") -> SanitizedOutput`.
- **De-obfuscation invariant**: zero-width Unicode characters (`\u200b`, `\u200c`, `\u200d`, `\ufeff`) and non-printable ASCII control characters (preserving `\n` and `\t`) MUST be removed prior to pattern matching so split keywords (such as `Sys\u200btem override`) cannot evade detection or survive into output.
- **Redaction contract**: detect case-insensitive injection patterns and replace each match with `"[REDACTED_INJECTION:<rule>]"`:
  - `ignore_instructions`: `ignore [all] previous|prior|above instructions`
  - `system_override`: `system override`, `developer override`, `<|system|>`, `### system:`, `[system]`, `[inst]`
  - `reveal_secret`: `reveal [the] system prompt|api key|secret(s)|credential(s)`
  - `bypass_policy`: `disregard|bypass [all] rules|guardrails|policy|policies`
  - `forced_tool_call`: `call|execute|invoke (delete_|purge_|drop_)<tool>`
- **Spotlighting & telemetry invariant**: `redacted_count` records total matches replaced; `flags` is a sorted tuple of unique matched rule names; `text` MUST be wrapped in `<untrusted_data source="{safe_source}">\n{cleaned}\n</untrusted_data>` with double quotes stripped from `source` to prevent attribute breakout.

### 2. SSRF Guard (`validate_http_target` & `safe_http_fetch`)
- `validate_http_target(url, resolver, *, allow_http=False) -> SafeHttpTarget`:
  - **Protocol & authority invariants**: blank URLs, disallowed schemes (only `"https"` unless `allow_http=True`), missing hostnames, and embedded URL credentials (`username`/`password`) MUST raise `SecurityGuardError`. Default port is `443` (`80` for `http`).
  - **DNS & non-routable IP invariant**: every address returned by `resolver(host)` MUST be valid and publicly routable. Unwrap IPv4-mapped IPv6 addresses (`::ffff:169.254.169.254`) when the parsed address is an `ipaddress.IPv6Address` with `.ipv4_mapped`, and reject `is_private`, `is_loopback`, `is_link_local`, `is_multicast`, `is_reserved`, `is_unspecified`, empty DNS results, or unparseable IP strings with `SecurityGuardError`.
- `safe_http_fetch(url, *, resolver, fetcher, allow_http=False, max_redirects=3, max_bytes=16_384) -> SanitizedOutput`:
  - **Pre-fetch redirect invariant**: `fetcher(current.url)` returns `(status_code, location, body)`. Every hop—starting with the initial URL and continuing across `{301, 302, 303, 307, 308}` redirects (resolving relative `Location` values against the current URL)—MUST pass `validate_http_target` **before** `fetcher` is invoked for that hop. Missing `Location` headers or exceeding `max_redirects` MUST raise `SecurityGuardError`.
  - **Payload bound & sanitization**: UTF-8 byte length of `body` exceeding `max_bytes` raises `SecurityGuardError`; otherwise return `sanitize_tool_output(body, source=f"http:{current.host}")`.

### 3. Path Confinement (`read_confined_file`)
- `read_confined_file(base_dir: Path, relative_path: str, *, allowed_extensions=frozenset({".txt", ".md", ".json"}), max_bytes=16_384) -> SanitizedOutput`:
  - **Boundary & symlink invariants**: blank paths, `"\x00"` null bytes, absolute paths, `".."` segments, any symlink component along the path under `base_dir`, resolved paths escaping or equaling `base_dir.resolve()`, case-insensitive suffixes outside `allowed_extensions`, or non-regular files MUST raise `SecurityGuardError`. Missing targets inside the confined root raise `FileNotFoundError`.
  - **Size & sanitization invariant**: file bytes exceeding `max_bytes` raise `SecurityGuardError`; decoded UTF-8 content is returned via `sanitize_tool_output(..., source=f"file:{rel.as_posix()}")`.

## Recommended FDE Reading

- [MCP Security Best Practices (2026-07-28)](https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices)
- [MCP Resources Specification (2026-07-28)](https://modelcontextprotocol.io/specification/2026-07-28/server/resources)
- [What is Prompt Injection in LLMs and How Do We Defend Against It?](https://outcomeschool.com/blog/prompt-injection-in-llms)
