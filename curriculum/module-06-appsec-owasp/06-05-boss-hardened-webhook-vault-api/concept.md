## Boss Fight: Hardened Multi-Tenant Webhook & Artifact Vault API

Combine every Module 13 security control into a hardened 4-module FastAPI application (`auth.py`, `ssrf_guard.py`, `vault.py`, `app.py`):

### Architecture & Exact Contracts
1. **`auth.py`:**
   - Key format passed in `X-API-Key` header: `"<tenant_id>.<secret>"` (exactly one dot separating non-empty `tenant_id` and non-empty `secret`).
   - `hash_api_secret(secret: str, *, salt: bytes | None = None) -> str` and `verify_api_secret(secret: str, stored_hash: str) -> bool` using `hashlib.scrypt` (`n=16384, r=8, p=1, dklen=32`) + `hmac.compare_digest`.
   - `authenticate_tenant(api_key: str | None, tenant_hashes: dict[str, str], dummy_hash: str) -> str | None`: extract `tenant_id` and `secret`; if malformed or `tenant_id` is absent, run `verify_api_secret("dummy-check", dummy_hash)` and return `None` cleanly. If present and valid, return `tenant_id`.
2. **`ssrf_guard.py`:**
   - `validate_webhook_url(url: str, resolver: Callable[[str], list[str]], *, allow_http: bool = False) -> str`: enforce HTTPS (unless `allow_http=True`), reject embedded credentials, empty resolution, and any private/loopback/link-local/IPv4-mapped IPv6 address (raising `ValueError`). Return cleaned URL string.
3. **`vault.py`:**
   - `save_tenant_artifact(base_dir: Path, tenant_id: str, name: str, content: bytes, *, max_bytes: int = 32_768) -> Path` and `read_tenant_artifact(base_dir: Path, tenant_id: str, name: str, *, max_bytes: int = 32_768) -> bytes`:
     - Confine under `(base_dir / tenant_id).resolve()`, allow suffixes `{".txt", ".json"}`, reject `"\x00"`, traversal, symlinks, and oversized payloads (`ValueError`), raise `FileNotFoundError` when absent.
4. **`app.py` (`create_app(*, tenant_hashes, vault_dir, resolver, dummy_hash=None) -> FastAPI`):**
   - Security middleware sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Cache-Control: no-store` on **every** response (`2xx` and `4xx`).
   - Authenticate via `X-API-Key`; invalid/missing key raises HTTP `401`.
   - Schemas `WebhookCreate` (`url: str`) and `ArtifactCreate` (`name: str`, `content: str`) MUST set `ConfigDict(extra="forbid")` (blocking mass assignment with `422`).
   - `POST /webhooks` (`201`): validate URL via `validate_webhook_url` (mapping `ValueError` -> HTTP `400`), return `{"id": int, "tenant_id": str, "url": str}`.
   - `POST /artifacts` (`201`): save UTF-8 `content` under tenant vault (mapping `ValueError` -> HTTP `400`), return `{"tenant_id": str, "name": str, "size_bytes": int}`.
   - `GET /artifacts/{name}` (`200`): read from tenant vault (`ValueError` -> `400`, `FileNotFoundError` -> `404` so cross-tenant access returns `404`), return `{"tenant_id": str, "name": str, "content": str}`.
