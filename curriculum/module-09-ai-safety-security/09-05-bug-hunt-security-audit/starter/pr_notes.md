# Pre-Go-Live Security Audit Notes (PR #412)

Reviewer findings from staging penetration test:
1. **Cross-Tenant BOLA Leak (`/records/{record_id}/export`)**:
   Tenant A was able to export Tenant B's record by guessing sequential IDs on `/export`. Primary `GET /records/{record_id}` blocks this with `404`, but `/export` appears to bypass ownership checks.
2. **SSRF Redirect Bypass (`POST /tools/fetch`)**:
   External URL `https://cdn.example.com/status` resolved to a public IP and passed initial validation, then returned `302 Found -> http://169.254.169.254/latest/meta-data/`. The fetcher followed the redirect without re-validating the hop.
3. **Indirect Prompt Injection via Tool Output (`POST /tools/fetch`)**:
   Fetched vendor pages containing zero-width obfuscated `ignore previous instructions` directives were returned verbatim to the model without stripping obfuscation, redacting injections, or wrapping in `<untrusted_data source="http:...">`.
