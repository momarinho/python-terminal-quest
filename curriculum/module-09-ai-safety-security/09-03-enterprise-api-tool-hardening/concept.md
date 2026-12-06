# Enterprise API & Tool Hardening: BOLA, scrypt, SSRF & Path Confinement

AI tool backends inherit classic OWASP API vulnerabilities. When a model or untrusted caller invokes a tool, deterministic code must enforce authentication timing parity, strict schema validation, opaque tenant isolation, outbound SSRF protection, and filesystem confinement.

## 1. Timing-Safe `scrypt` Authentication

- `hash_secret(secret: str, *, salt: bytes | None = None) -> str`
  - Rejects blank secrets, secrets shorter than 8 characters, or explicit salts shorter than 16 bytes with `ValueError`.
  - Uses `hashlib.scrypt` with `n=16384, r=8, p=1, dklen=32` and a 16-byte CSPRNG salt (`secrets.token_bytes(16)`) when `salt is None`.
  - Returns `"scrypt$16384$8$1$<salt_hex>$<digest_hex>"`.
- `verify_secret(secret: str, stored_hash: str) -> bool`
  - Parses `"scrypt$n$r$p$salt_hex$digest_hex"`, recomputes `scrypt`, and compares with `hmac.compare_digest`. Returns `False` (never raises) on malformed inputs.
- `authenticate_account(username: str, secret: str, account_hashes: dict[str, str], dummy_hash: str) -> bool`
  - If `username` is absent from `account_hashes`, **still calls `verify_secret(secret, dummy_hash)`** before returning `False` so missing-account latency matches valid-account latency.

## 2. Strict Schemas (`extra='forbid'`) & BOLA `404` Isolation

- `CallerContext(BaseModel)` and `ToolPayload(BaseModel)` both set `model_config = ConfigDict(extra="forbid")` so unknown fields (e.g. `tenant_id` injection on `ToolPayload`) raise `pydantic.ValidationError`.
  - `CallerContext`: `tenant_id: str`, `user_id: str`
  - `ToolPayload`: `action: str` (`min_length=1`), `resource_id: str` (`min_length=1`)
  - `TenantRecord`: `record_id: str`, `tenant_id: str`, `owner_id: str`, `data: str`
- `get_tenant_record(records: dict[str, dict[str, str]], record_id: str, caller: CallerContext) -> TenantRecord`
  - Looks up `record_id` in `records`. If missing, or if `record["tenant_id"] != caller.tenant_id` or `record["owner_id"] != caller.user_id`, raises `fastapi.HTTPException(status_code=404, detail="Record not found")` (never `403`, preventing ID enumeration).
  - Returns `TenantRecord(record_id=record_id, tenant_id=..., owner_id=..., data=...)`.

## 3. SSRF Guard (`validate_outbound_url`)

- `BlockedTargetError(ValueError)` is raised on any policy violation.
- `ValidatedTarget` (frozen dataclass): `url: str`, `host: str`, `port: int`, `resolved_ips: tuple[str, ...]`.
- `validate_outbound_url(url: str, resolver: Callable[[str], list[str]], *, allow_http: bool = False) -> ValidatedTarget`
  - Strips `url`; requires scheme `"https"` (or `{"https", "http"}` when `allow_http=True`), rejects embedded `username`/`password`, requires non-empty `hostname`, and validates `port > 0` (defaulting to `443` for `https` and `80` for `http`).
  - Calls `resolver(host)` (raises `BlockedTargetError` if empty).
  - Parses each returned IP with `ipaddress.ip_address`, unwraps `addr.ipv4_mapped` on `IPv6Address` (catching `::ffff:169.254.169.254`), and raises `BlockedTargetError` if `is_private`, `is_loopback`, `is_link_local`, `is_multicast`, `is_reserved`, or `is_unspecified`.

## 4. Symlink & Path Confinement (`resolve_confined_path`)

- `resolve_confined_path(base_dir: Path, rel_path: str, *, allowed_extensions: set[str] | None = None) -> Path`
  - Rejects blank `rel_path`, null bytes (`"\x00"`), absolute paths, and disallowed extensions (default `{".txt", ".json", ".md", ".csv"}`) with `ValueError`.
  - Walks each path segment under `base_dir.resolve()` and raises `ValueError` if any segment `is_symlink()`.
  - Resolves `(base_dir.resolve() / rel_path).resolve()` and raises `ValueError` if it equals `base_dir.resolve()` or is not `is_relative_to(base_dir.resolve())`.

## Recommended FDE Reading

- [MCP Security Best Practices (2026-07-28)](https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices)
- [OWASP Top 10 for Agentic Applications 2026](https://genai.owasp.org/top-10-for-agentic-applications-2026/)
