# Bug Hunt: Pre-Go-Live Security Audit

A partner team submitted `gateway_audit.py` for pre-go-live sign-off. The unit tests for happy paths pass, but `pr_notes.md` flags three subtle security regressions that must be fixed before production release.

## Audit Scope & Contracts

1. **Tenant Isolation on `/records/{record_id}` & `/records/{record_id}/export` (OWASP API1 BOLA)**
   - Both routes require `X-Tenant-ID` and `X-User-ID` headers (`401` if missing/blank).
   - Both routes must verify `record["tenant_id"] == actor.tenant_id` AND `record["owner_id"] == actor.user_id`, returning `HTTP 404` (`detail="Record not found"`) on missing or unauthorized lookups.
2. **Redirect-Safe SSRF Guard on `POST /tools/fetch` (OWASP API7)**
   - Request schema `FetchRequest(url: str)` uses `ConfigDict(extra="forbid")`.
   - `fetch_with_redirects(url, fetcher, resolver, max_redirects=3)` must validate the initial URL and **every** `301/302/303/307/308` `Location` redirect hop via `validate_outbound_url` (blocking `169.254.169.254`, `::ffff:169.254.169.254`, loopback, and RFC 1918 targets, and raising `BlockedTargetError` if redirects exceed `max_redirects` or omit `Location`).
   - `POST /tools/fetch` returns HTTP `400` when `BlockedTargetError` is raised.
3. **Indirect Prompt Injection Sanitization on Fetched Tool Output (OWASP LLM01 / LLM10)**
   - Fetched HTTP bodies must be normalized (stripping zero-width characters `\u200b`, `\u200c`, `\u200d`, `\ufeff`, `\u2060`), neutralized for embedded `<untrusted_data` / `</untrusted_data>` tags, redacted for prompt-injection rules (`[REDACTED_INJECTION:<rule_name>]`), and wrapped in `<untrusted_data source="http:{safe_target.host}">\n...\n</untrusted_data>`.
   - `POST /tools/fetch` returns `{"url": final_url, "content": sanitized.text, "flags": list(sanitized.flags)}`.

## Recommended FDE Reading

- [MCP Security Best Practices (2026-07-28)](https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices)
- [OWASP Top 10 for LLM Applications 2026](https://genai.owasp.org/top-10-for-llm-applications-2026/)
