## Boss Fight: Hardened Multi-Tenant Webhook & Artifact Vault API

Combine every Module 6 security control into a hardened 4-module FastAPI application (`auth.py`, `ssrf_guard.py`, `vault.py`, `app.py`):

### Architecture & Exact Contracts
1. **`auth.py`:**
   - Key format passed in `X-API-Key` header: `"<tenant_id>.<secret>"` (stripped of outer whitespace, with **exactly one** dot separating non-empty `tenant_id` and non-empty `secret`).
   - `hash_api_secret(secret: str, *, salt: bytes | None = None) -> str`: reject non-string, blank/whitespace-only, or `< 8`-char secrets with `ValueError`; generate `16` random bytes via `secrets.token_bytes(16)` when `salt is None` (or raise `ValueError` if `len(salt) < 16`); derive `32` bytes via `hashlib.scrypt(..., n=16384, r=8, p=1, dklen=32)` and return `"scrypt$16384$8$1$<salt_hex>$<digest_hex>"`.
   - `verify_api_secret(secret: str, stored_hash: str) -> bool`: fail closed (`False`) on non-string inputs, non-`scrypt` or non-6-part strings, invalid/non-positive `(n, r, p)` (`n <= 1`, `r <= 0`, `p <= 0`), or invalid/empty hex salt/digest; compare digests with `hmac.compare_digest`.
   - `authenticate_tenant(api_key: str | None, tenant_hashes: dict[str, str], dummy_hash: str) -> str | None`: if `api_key` is missing/malformed (`count(".") != 1`, empty `tenant_id`, or empty `secret`) or `tenant_id` is absent from `tenant_hashes`, **always** invoke `verify_api_secret(..., dummy_hash)` to preserve timing parity and return `None`. If present and valid, return `tenant_id`.
2. **`ssrf_guard.py`:**
   - `pin_webhook_url(url: str, resolver: Callable[[str], list[str]], *, allow_http: bool = False) -> tuple[str, str]`: strip `url`, enforce `"https"` (unless `allow_http=True`, which also permits `"http"`), require non-empty `hostname`, reject embedded credentials (`username` or `password`), reject empty resolution or unparseable IPs, and reject any private, loopback, link-local, multicast, reserved, unspecified, or IPv4-mapped IPv6 address (guarding `isinstance(addr, ipaddress.IPv6Address)` before checking `addr.ipv4_mapped`, raising `ValueError`). Return `(cleaned_url, pinned_ip)` using the first validated resolved IP so callers do not re-resolve DNS.
   - `validate_webhook_url(url: str, resolver: Callable[[str], list[str]], *, allow_http: bool = False) -> str`: validate using the same rules and return the cleaned URL string.
3. **`vault.py`:**
   - `save_tenant_artifact(base_dir: Path, tenant_id: str, name: str, content: bytes, *, max_bytes: int = 32_768) -> Path` and `read_tenant_artifact(base_dir: Path, tenant_id: str, name: str, *, max_bytes: int = 32_768) -> bytes`:
     - Validate `tenant_id` (non-blank, no `/`, `\`, or `..`), confine strictly under `(base_dir / tenant_id).resolve()`, allow suffixes `{".txt", ".json"}` (case-insensitive), reject blank `name`, `"\x00"`, absolute paths, traversal, symlinks along any path component, and payloads exceeding `max_bytes` (`ValueError`).
     - In `read_tenant_artifact`, raise `FileNotFoundError` when the confined target does not exist or is not a regular file, and raise `ValueError` if the stored file exceeds `max_bytes`.
4. **`app.py` (`create_app(*, tenant_hashes, vault_dir, resolver, dummy_hash=None, fetcher=None) -> FastAPI`):**
   - Security middleware sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Cache-Control: no-store` on **every** response (`2xx` and `4xx`, including `400`, `401`, `404`, and `422`).
   - Authenticate via `X-API-Key` using `authenticate_tenant` (generating a fallback `dummy_hash` via `hash_api_secret` when `dummy_hash is None`); invalid/missing keys (including keys with `count('.') != 1`) raise HTTP `401`.
   - Schemas `WebhookCreate` (`url: str = Field(min_length=1)`) and `ArtifactCreate` (`name: str = Field(min_length=1)`, `content: str`) MUST set `ConfigDict(extra="forbid")` (blocking extra/mass-assignment fields on both `POST /webhooks` and `POST /artifacts` with HTTP `422`).
   - Return sanitized generic `detail` messages on HTTP `400` responses—never expose raw `str(exc)` containing internal IPs, hostnames, or filesystem paths.
   - `POST /webhooks` (`201`): validate & pin URL via `pin_webhook_url` (mapping `ValueError` -> sanitized HTTP `400`), invoke `fetcher(clean_url, pinned_ip)` when `fetcher` is provided, and return `{"id": int, "tenant_id": str, "url": str}`.
   - `POST /artifacts` (`201`): save UTF-8 `content` under tenant vault (`save_tenant_artifact`, mapping `ValueError` -> sanitized HTTP `400`), return `{"tenant_id": str, "name": str, "size_bytes": int}`.
   - `GET /artifacts/{name:path}` (`200`): read from tenant vault (`read_tenant_artifact`, mapping `ValueError` -> sanitized `400`, `FileNotFoundError` -> `404` so cross-tenant access returns `404`), return `{"tenant_id": str, "name": str, "content": str}`.
