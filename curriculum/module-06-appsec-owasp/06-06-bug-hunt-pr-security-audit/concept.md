## Bug Hunt: PR #418 Security Review

Read `pr_notes.md`, `app.py`, and `guards.py`. There are **no `# TODO` stubs**—all happy-path functional endpoints return `200 OK`, yet the PR ships **high-severity OWASP flaws**:

1. **Secondary-Route & Artifact BOLA + Error Exposure (OWASP API1 / API8) in `app.py`:**
   * `GET /reports/{report_id}` verifies `record["tenant_id"] == tenant_id`, **but** `GET /reports/{report_id}/export` skips the ownership check, and `GET /artifacts/{file_path:path}` reads from a shared `base_dir` without scoping by `tenant_id`.
   * Both `/artifacts/{file_path:path}` and `/preview` also leak raw `str(exc)` in HTTP `400` responses, exposing internal IPs, hostnames, or filesystem paths.
   * **Contract:** Enforce `record["tenant_id"] == tenant_id` on **both** report routes and raise `HTTPException(status_code=404, detail="Report not found")` when unauthorized or missing. Scope `GET /artifacts/{file_path:path}` strictly under `base_dir / tenant_id` (returning `404` when absent for that tenant, `400` on invalid/escaping paths), and return sanitized generic `detail` messages on HTTP `400` responses (never raw `str(exc)`).

2. **IPv4-Mapped IPv6, DNS Rebinding & Redirect-Hop SSRF (OWASP API7) in `guards.py`:**
   * `validate_outbound_url(url, resolver)` checks `addr.is_private` directly without unwrapping `addr.ipv4_mapped`, allowing `::ffff:169.254.169.254` or `::ffff:127.0.0.1`—and remember that `.ipv4_mapped` only exists on `ipaddress.IPv6Address` (accessing it on `IPv4Address` raises `AttributeError`), so guard with `isinstance(addr, ipaddress.IPv6Address)`.
   * `fetch_with_redirects(url, resolver, http_fetch, max_hops=3)` validates only the initial URL, passes an unpinned hostname to `http_fetch(url, pinned_ip)` (risking DNS rebinding / TOCTOU), and follows HTTP `301`/`302`/`307`/`308` `Location` headers unchecked.
   * **Contract:** Only allow `https` scheme with non-empty hostname and no embedded credentials; reject empty `resolver(hostname)` (`[]`) or unparseable/invalid IP strings with `SecurityAuditError`; guard `isinstance(addr, ipaddress.IPv6Address)` before checking `addr.ipv4_mapped or addr` against `is_private`, `is_loopback`, `is_link_local`, `is_reserved`, `is_multicast`, and `is_unspecified`. In `fetch_with_redirects`, pass the validated resolved IP as `pinned_ip` to `http_fetch(current_url, pinned_ip)` on every hop, match the `Location` header case-insensitively (rejecting missing/blank values), and re-validate every redirect target before fetching (raising `SecurityAuditError` on violation or hop limit exceeded).

3. **Prefix-Bypass & Symlink Traversal in `guards.py` (`resolve_report_file(base_dir, rel_path)`):**
   * Naive `os.path.normpath` + `startswith` permits sibling directory prefix collisions (`reports_secret`) and symlinks inside `base_dir` escaping outside.
   * **Contract:** Reject blank paths, null bytes (`\x00`), or absolute paths, resolve `base_root = base_dir.resolve()` and `target = (base_root / rel_path).resolve()`, verify `target != base_root` and `target.is_relative_to(base_root)`, and raise `SecurityAuditError` on escape.
