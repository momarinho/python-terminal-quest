# Boss: Hardened Enterprise AI Trust & Tool Security Gateway

In this Boss challenge, you will assemble the complete defense-in-depth stack for an enterprise AI Trust & Tool Security Gateway in `trust_gateway.py`.

## 1. Timing-Safe `scrypt` API-Key Store (`ApiKeyStore`)

- `register_key(key_id, raw_secret, tenant_id, user_id, *, approved_side_effects=False)` hashes `raw_secret` with `hashlib.scrypt` (`n=16384, r=8, p=1, dklen=32`) and a 16-byte CSPRNG salt.
- `authenticate(key_id, raw_secret) -> CallerContext | None`:
  - If `key_id` is not registered, **still executes `scrypt` against a precomputed `dummy_hash`** to preserve timing parity before returning `None`.
  - Uses `hmac.compare_digest` and returns `CallerContext(tenant_id=..., user_id=..., approved_side_effects=...)` on match.

## 2. Input & Output Guardrails

- `check_input_guardrail(prompt: str, max_tokens: int = 200) -> tuple[bool, str, str | None]`:
  - Applies NFKC normalization + strips zero-width chars (`\u200b`, `\u200c`, `\u200d`, `\ufeff`, `\u2060`) + control chars (except `\n`, `\t`).
  - Rejects empty prompts (`"EMPTY_INPUT"`), `len(words) > max_tokens` (`"TOKEN_BUDGET_EXCEEDED"`), and direct prompt injection (`"PROMPT_INJECTION"`).
  - Redacts emails (`[REDACTED_EMAIL]`), SSNs (`[REDACTED_SSN]`), and API secrets (`[REDACTED_SECRET]`).
- `sanitize_tool_output(raw_text: str, *, source: str) -> tuple[str, tuple[str, ...]]`:
  - Normalizes, neutralizes `<untrusted_data` / `</untrusted_data>` (`[ESCAPED_TAG]`), redacts indirect prompt injections (`[REDACTED_INJECTION:<rule>]`), redacts PII, and wraps in `<untrusted_data source="{safe_source}">\n...\n</untrusted_data>`.

## 3. Strict Tool Execution & Approval Gates (`EnterpriseTrustGateway`)

All tool argument models (`FetchArgs`, `ReadFileArgs`, `DeleteArtifactArgs`) and HTTP request models (`PromptRequest`, `ToolCallRequest`) must use `ConfigDict(extra="forbid")`.

`call_tool(caller, tool_name, arguments)` supports three tools and raises `GatewayPolicyError` (recording a `"BLOCKED"` `AuditEntry`) on any violation:
1. `"fetch_url"`: validates URL and every `301/302/303/307/308` redirect hop (`max_redirects=3`) via `validate_outbound_url` (blocking `169.254.169.254`, `::ffff:169.254.169.254`, private/loopback IPs, embedded credentials), then sanitizes body with `sanitize_tool_output(..., source=f"http:{safe_target.host}")`. Returns `{"tool": "fetch_url", "url": safe_target.url, "content": text, "flags": list(flags)}`.
2. `"read_file"`: confines `rel_path` inside `base_dir` (rejecting null bytes, `..`, absolute paths, symlinks, and extensions outside `{".txt", ".json", ".md", ".csv"}`), reads UTF-8 text, and sanitizes via `sanitize_tool_output(..., source=f"file:{rel_path}")`. Returns `{"tool": "read_file", "path": rel_path, "content": text, "flags": list(flags)}`.
3. `"delete_artifact"`: requires `caller.approved_side_effects is True` (otherwise raises `GatewayPolicyError("Side-effect tool requires approval")`), confines `rel_path`, deletes the file, and returns `{"tool": "delete_artifact", "path": rel_path, "deleted": True}`.

## 4. FastAPI Surface (`create_gateway_app`)

- Authenticates every request via `X-Key-ID` and `X-Key-Secret` headers (`401` if missing or invalid).
- `POST /prompt`: returns `400` if blocked, `200` with `{"allowed": True, "sanitized_prompt": ...}` if allowed.
- `POST /tools/call`: returns `403` when `GatewayPolicyError` mentions `"approval"`, `400` on other `GatewayPolicyError`, `200` on success.
- `GET /audit`: returns `{"entries": [...]}` filtered strictly to `caller.tenant_id`.

## Recommended FDE Reading

- [OWASP Top 10 for Agentic Applications 2026](https://genai.owasp.org/top-10-for-agentic-applications-2026/)
- [OWASP Securing Agentic Applications V2](https://genai.owasp.org/resource/securing-agentic-applications-v2/)
- [MCP Security Best Practices (2026-07-28)](https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices)
