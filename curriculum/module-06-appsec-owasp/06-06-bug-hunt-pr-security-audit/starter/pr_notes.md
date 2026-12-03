# PR #418 — Report Export, Webhook Preview & Artifact Download

Author note:
> Added `/reports/{report_id}/export`, outbound preview fetch with redirects, and download path resolution.
> Happy-path smoke tests passed locally for Tenant A!

Reviewer checklist:
- [ ] Verify tenant isolation across BOTH `/reports/{id}` and secondary `/export` endpoint (OWASP API1)
- [ ] Verify SSRF protection handles IPv4-mapped IPv6 (`::ffff:169.254.169.254`) and HTTP redirect hops (OWASP API7)
- [ ] Verify artifact path resolution blocks sibling prefixes and symlink escapes
