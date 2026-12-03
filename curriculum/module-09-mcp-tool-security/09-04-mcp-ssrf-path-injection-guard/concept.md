# Hardening MCP Tools: SSRF, Path Confinement & Indirect Prompt Injection

When an LLM invokes an HTTP fetch or file-reading MCP tool, a single missing boundary lets an attacker reach cloud metadata (`169.254.169.254`), escape the workspace via symlinks, or smuggle indirect prompt injections back into the model's context.

## Contract (`tool_guards.py`)

### Types
- `SecurityGuardError(ValueError)`: raised for any SSRF, path confinement, symlink, extension, redirect, or `max_bytes` violation.
- `SafeHttpTarget(url: str, host: str, port: int, resolved_ips: tuple[str, ...])`
- `SanitizedOutput(text: str, redacted_count: int, flags: tuple[str, ...])`

### 1. Indirect Prompt Injection Sanitization (`sanitize_tool_output`)
- `sanitize_tool_output(raw_text: str, *, source: str = "external") -> SanitizedOutput`:
  - Strip zero-width characters (`\u200b`, `\u200c`, `\u200d`, `\ufeff`) and ASCII control characters (preserving `\n` and `\t`) before matching so obfuscation cannot evade detection.
  - Detect and replace case-insensitive injection patterns with `"[REDACTED_INJECTION:<rule>]"`:
    - `ignore_instructions`: `ignore [all] previous|prior|above instructions`
    - `system_override`: `system override`, `developer override`, `<|system|>`, `### system:`, `[system]`, `[inst]`
    - `reveal_secret`: `reveal [the] system prompt|api key|secret(s)|credential(s)`
    - `bypass_policy`: `disregard|bypass [all] rules|guardrails|policy|policies`
    - `forced_tool_call`: `call|execute|invoke (delete_|purge_|drop_)<tool>`
  - Track `redacted_count` and sorted unique `flags`.
  - Wrap the cleaned text in `<untrusted_data source="{source}">\n{cleaned}\n</untrusted_data>`.

### 2. SSRF Guard (`validate_http_target` & `safe_http_fetch`)
- `validate_http_target(url, resolver, *, allow_http=False) -> SafeHttpTarget`:
  - Require `https` (or `http` only when `allow_http=True`), non-empty `hostname`, and no `username`/`password` (`https://ok@127.0.0.1`).
  - Resolve IPs via `resolver(hostname)`, unwrap `ip.ipv4_mapped`, and reject `is_private`, `is_loopback`, `is_link_local`, `is_multicast`, `is_reserved`, or `is_unspecified` (including empty/invalid IP lists).
- `safe_http_fetch(url, *, resolver, fetcher, allow_http=False, max_redirects=3, max_bytes=16_384) -> SanitizedOutput`:
  - Validate `url`, call `fetcher(current.url) -> (status_code, location, body)`, follow `{301, 302, 303, 307, 308}` up to `max_redirects` resolving relative hops via `urljoin` and re-validating every hop **before** fetching it.
  - Enforce `len(body.encode("utf-8")) <= max_bytes`, then return `sanitize_tool_output(body, source=f"http:{current.host}")`.

### 3. Path Confinement (`read_confined_file`)
- `read_confined_file(base_dir: Path, relative_path: str, *, allowed_extensions=frozenset({".txt", ".md", ".json"}), max_bytes=16_384) -> SanitizedOutput`:
  - Reject blank paths, `"\x00"`, absolute paths, and `".."` segments with `SecurityGuardError`.
  - Walk components under `base_dir` rejecting any symlink (`is_symlink()`), verify `resolved.is_relative_to(base_dir.resolve())` and `resolved != base_dir.resolve()`, require `suffix.lower() in allowed_extensions`, raise `FileNotFoundError` if missing, enforce `max_bytes`, and return `sanitize_tool_output(...)`.
