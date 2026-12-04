# PR #418 — Report Export, Webhook Preview & Artifact Download

Author note:
> Added `/reports/{report_id}/export`, outbound preview fetch with redirects, and download path resolution.
> Happy-path smoke tests passed locally for Tenant A!

Audit scope:
- Review all new and existing routes in `app.py` for multi-tenant access control and error-handling hygiene.
- Review outbound URL handling and redirect resolution in `guards.py` for SSRF and DNS/transport edge cases.
- Review file path resolution in `guards.py` for boundary confinement across directories and filesystem links.
