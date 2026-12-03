## Bug Hunt: PR #418 Security Review

Read `pr_notes.md`, `app.py`, and `guards.py`. There are **no `# TODO` stubs**—all happy-path functional endpoints return `200 OK`, yet the PR ships **3 high-severity OWASP flaws**:

1. **Secondary-Route BOLA (OWASP API1) in `app.py`:**
   * `GET /reports/{report_id}` verifies `record["tenant_id"] == tenant_id`, **but** `GET /reports/{report_id}/export` skips the ownership check.
   * **Contract:** Enforce `record["tenant_id"] == tenant_id` on **both** routes and raise `HTTPException(status_code=404, detail="Report not found")` when unauthorized or missing.

2. **IPv4-Mapped IPv6 & Redirect-Hop SSRF (OWASP API7) in `guards.py`:**
   * `validate_outbound_url(url, resolver)` checks `addr.is_private` directly without unwrapping `addr.ipv4_mapped`, allowing `::ffff:169.254.169.254` or `::ffff:127.0.0.1`.
   * `fetch_with_redirects(url, resolver, http_fetch, max_hops=3)` validates only the initial URL and follows HTTP `301`/`302`/`307`/`308` `Location` headers unchecked.
   * **Contract:** Only allow `https` scheme with non-empty hostname; resolve host IPs via `resolver(hostname)`, unwrap `addr.ipv4_mapped or addr` (`is_private`, `is_loopback`, `is_link_local`, `is_reserved`, `is_multicast`, `is_unspecified`), and re-validate every redirect target (raising `SecurityAuditError` on any violation or hop limit exceeded).

3. **Prefix-Bypass & Symlink Traversal in `guards.py` (`resolve_report_file(base_dir, rel_path)`):**
   * Naive `os.path.normpath` + `startswith` permits sibling directory prefix collisions (`reports_secret`) and symlinks inside `base_dir` escaping outside.
   * **Contract:** Reject blank paths, null bytes (`\x00`), or absolute paths, resolve `base_root = base_dir.resolve()` and `target = (base_root / rel_path).resolve()`, verify `target != base_root` and `target.is_relative_to(base_root)`, and raise `SecurityAuditError` on escape.
