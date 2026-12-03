# Bug Hunt: Hardening an MCP Server Under Incident Investigation

Read `incident.log` and `server.py`. Happy-path functional calls already pass, yet production telemetry shows three active security vulnerabilities inside `VulnerableMCPServer` (fix `server.py` while keeping the public class/method signatures intact).

## Incident Findings & Required Fixes (`server.py`)

1. **Argument Injection & Permissive Schema (`export_audit_bundle`)**:
   - Configure `ExportAuditArgs` and `FetchResourceArgs` with `ConfigDict(extra="forbid")` so unexpected tool arguments raise `SecurityViolationError` (or `ValidationError` caught cleanly).
   - Reject blank `pattern` or any `pattern.strip().startswith("-")` (flag injection such as `--checkpoint-action=exec=...`), reject blank/`"\x00"`/absolute/`".."` `target_dir`, and place `"--"` end-of-options marker right before `[pattern, target_dir]` in the generated `argv`: `["tar", "-czf", "audit.tar.gz", "--", pattern, target_dir]`.

2. **SSRF Bypass in `fetch_resource`**:
   - Replace the naive `"localhost"`/`"127.0.0.1"` string check with full URL & DNS validation via `self._resolver`:
     - Allow only `"https"` scheme, non-empty `hostname`, and reject embedded URL credentials (`username`/`password`).
     - Resolve every IP via `self._resolver(hostname)`, unwrap `ip.ipv4_mapped`, and reject `is_private`, `is_loopback`, `is_link_local`, `is_multicast`, `is_reserved`, `is_unspecified`, empty DNS results, or unparseable IPs with `SecurityViolationError`.
     - Follow redirects (`301, 302, 303, 307, 308`, up to `max_redirects=3`) by resolving relative `Location` via `urljoin` and re-validating every hop **before** invoking `self._fetcher`.

3. **Indirect Prompt Injection Overwrite (`fetch_resource` & `read_resource`)**:
   - Strip zero-width characters (`\u200b`, `\u200c`, `\u200d`, `\ufeff`) and non-printable ASCII control chars (except `\n`, `\t`), replace directive patterns (`ignore_instructions`, `system_override`, `reveal_secret`, `bypass_policy`, `forced_tool_call`) with `"[REDACTED_INJECTION:<rule>]"`, and wrap both fetched HTTP text and resource text inside `<untrusted_data source="...">\n...\n</untrusted_data>`.
