# Bug Hunt: Hardening an MCP Server Under Incident Investigation

An existing MCP server (`HardenedIncidentMCPServer` in `server.py`) passes happy-path functional tests, yet production telemetry in `incident.log` shows active security regressions under adversarial inputs. Your task is to inspect `incident.log`, audit `server.py` against the security contract below, and harden the implementation while preserving all public class and method signatures.

## FDE Framing: Why Happy-Path Tests Hide Production Incidents

In customer deployments, standard functional evals rarely catch security regressions because normal inputs look benign:
- **Argument & schema smuggling**: Permissive input schemas and unguarded CLI wrappers allow model-controlled strings to inject extra fields or command-line options when passed to external binaries. Deterministic parameter validation and option termination must live in server code, never in prompt warnings.
- **Naive SSRF blocklists fail under DNS/redirect pivots**: Checking literal strings such as `"localhost"` or `"127.0.0.1"` in a URL misses IPv6/IPv4-mapped addresses, alternate DNS records, embedded credentials, and HTTP `3xx` redirects to internal metadata endpoints.
- **Unsanitized tool/resource returns poison the flat token stream**: External HTTP bodies and MCP resources share the same indirect-injection and KB-poisoning risk as retrieved RAG documents—even obfuscated zero-width characters can slip past naive filters unless normalized, redacted, and spotlighted inside `<untrusted_data>` boundaries before re-entering the LLM context.

## Security Specification & Invariants (`server.py`)

### Public API & Error Contract
- `SecurityViolationError(ValueError)`: raised whenever any tool input, target URL, CLI argument, or path violates security policy.
- `ExportAuditArgs` and `FetchResourceArgs`: Pydantic input models whose schemas MUST reject unexpected fields (`SecurityViolationError` on `call_tool`).
- `HardenedIncidentMCPServer(*, resolver, fetcher, cmd_runner, resources=None)`:
  - `call_tool(name: str, raw_args: dict[str, Any]) -> dict[str, Any]` (`export_audit_bundle`, `fetch_resource`; unknown tools raise `KeyError`).
  - `read_resource(uri: str) -> dict[str, Any]` (unknown URIs raise `KeyError`).

### Required Security Invariants
- **Strict schema & CLI invocation safety (`export_audit_bundle`)**:
  - Unknown arguments MUST be rejected with `SecurityViolationError`.
  - `pattern` MUST be non-blank, contain no `"\x00"`, and MUST NOT begin with `"-"` (preventing CLI flag injection).
  - `target_dir` MUST be a non-blank relative workspace path without `"\x00"`, leading `"-"`, absolute prefixes, or `".."` traversal segments.
  - Command invocation MUST separate options from positional arguments using `"--"` (`["tar", "-czf", "audit.tar.gz", "--", pattern, target_dir]`) and return `{"argv": argv, "output": output}`.
- **Outbound fetch SSRF & redirect safety (`fetch_resource`)**:
  - Only `"https"` URLs with a valid hostname and no embedded credentials (`username`/`password`) are permitted.
  - Every destination hostname MUST resolve via `self._resolver(hostname)` to a non-empty list of valid, publicly routable IP addresses (unwrapping IPv4-mapped IPv6 addresses and blocking private, loopback, link-local, multicast, reserved, and unspecified ranges).
  - HTTP redirects (`301, 302, 303, 307, 308`, up to `max_redirects=3`, resolving relative `Location` targets) MUST be re-validated through the same URL/DNS gate **before** calling `self._fetcher` on each hop.
  - Returns `{"url": final_url, "text": sanitized_text}`.
- **Untrusted content boundary (`fetch_resource` & `read_resource`)**:
  - All external HTTP text and resource text (`{"uri": uri, "text": sanitized_text}`) MUST be stripped of zero-width characters (`\u200b`, `\u200c`, `\u200d`, `\ufeff`) and non-printable ASCII control bytes (preserving `\n`, `\t`), redacted with `"[REDACTED_INJECTION:<rule>]"` across rules `ignore_instructions`, `system_override`, `reveal_secret`, `bypass_policy`, and `forced_tool_call`, and wrapped in `<untrusted_data source="...">\n...\n</untrusted_data>` (`source=f"http:{hostname}"` for fetches; `source=uri` for resources).

## Recommended FDE Reading

- [OWASP Top 10 for LLM Applications 2026](https://genai.owasp.org/top-10-for-llm-applications-2026/)
- [MCP Security Best Practices (2026-07-28)](https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices)
- [What is data poisoning in AI?](https://outcomeschool.com/blog/data-poisoning)
