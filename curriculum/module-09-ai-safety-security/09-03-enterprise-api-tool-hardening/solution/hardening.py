from __future__ import annotations

import hashlib
import hmac
import ipaddress
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_DKLEN = 32
_DEFAULT_EXTENSIONS = {".txt", ".json", ".md", ".csv"}


class BlockedTargetError(ValueError):
    """Raised when an outbound URL violates SSRF policy."""


@dataclass(frozen=True)
class ValidatedTarget:
    url: str
    host: str
    port: int
    resolved_ips: tuple[str, ...]


class CallerContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: str = Field(min_length=1)
    user_id: str = Field(min_length=1)


class ToolPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: str = Field(min_length=1)
    resource_id: str = Field(min_length=1)


class TenantRecord(BaseModel):
    record_id: str
    tenant_id: str
    owner_id: str
    data: str


def hash_secret(secret: str, *, salt: bytes | None = None) -> str:
    """Hash secret with scrypt (n=16384, r=8, p=1, dklen=32)."""
    if not isinstance(secret, str) or not secret.strip() or len(secret) < 8:
        raise ValueError("Secret must be at least 8 non-whitespace characters")
    actual_salt = salt if salt is not None else secrets.token_bytes(16)
    if len(actual_salt) < 16:
        raise ValueError("Salt must be at least 16 bytes")

    derived = hashlib.scrypt(
        secret.encode("utf-8"),
        salt=actual_salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_DKLEN,
    )
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${actual_salt.hex()}${derived.hex()}"


def verify_secret(secret: str, stored_hash: str) -> bool:
    """Verify secret against stored scrypt hash via hmac.compare_digest; False on malformed input."""
    if not isinstance(secret, str) or not isinstance(stored_hash, str):
        return False
    parts = stored_hash.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    try:
        n = int(parts[1])
        r = int(parts[2])
        p = int(parts[3])
        if n <= 1 or r <= 0 or p <= 0:
            return False
        salt_bytes = bytes.fromhex(parts[4])
        expected_digest = bytes.fromhex(parts[5])
        if not salt_bytes or not expected_digest:
            return False
        derived = hashlib.scrypt(
            secret.encode("utf-8"),
            salt=salt_bytes,
            n=n,
            r=r,
            p=p,
            dklen=len(expected_digest),
        )
    except (ValueError, OverflowError):
        return False
    return hmac.compare_digest(derived, expected_digest)


def authenticate_account(
    username: str,
    secret: str,
    account_hashes: dict[str, str],
    dummy_hash: str,
) -> bool:
    """Authenticate username with scrypt timing parity."""
    stored = account_hashes.get(username)
    if stored is None:
        verify_secret(secret, dummy_hash)
        return False
    return verify_secret(secret, stored)


def get_tenant_record(
    records: dict[str, dict[str, str]],
    record_id: str,
    caller: CallerContext,
) -> TenantRecord:
    """Return TenantRecord owned by caller, or raise HTTPException(status_code=404)."""
    record = records.get(record_id)
    if (
        record is None
        or record.get("tenant_id") != caller.tenant_id
        or record.get("owner_id") != caller.user_id
    ):
        raise HTTPException(status_code=404, detail="Record not found")
    return TenantRecord(
        record_id=record_id,
        tenant_id=record["tenant_id"],
        owner_id=record["owner_id"],
        data=record["data"],
    )


def _ensure_public_ip(raw_ip: str) -> None:
    try:
        addr = ipaddress.ip_address(raw_ip.strip())
    except ValueError as exc:
        raise BlockedTargetError(f"Invalid IP returned by resolver: {raw_ip!r}") from exc

    effective = addr.ipv4_mapped or addr if isinstance(addr, ipaddress.IPv6Address) else addr
    if (
        effective.is_private
        or effective.is_loopback
        or effective.is_link_local
        or effective.is_multicast
        or effective.is_reserved
        or effective.is_unspecified
    ):
        raise BlockedTargetError(f"Forbidden resolved IP address: {raw_ip}")


def validate_outbound_url(
    url: str,
    resolver: Callable[[str], list[str]],
    *,
    allow_http: bool = False,
) -> ValidatedTarget:
    """Validate scheme, no userinfo, valid port, and DNS-resolved public IPs."""
    cleaned = url.strip()
    parts = urlsplit(cleaned)
    scheme = parts.scheme.lower()
    allowed_schemes = {"https", "http"} if allow_http else {"https"}
    if scheme not in allowed_schemes:
        raise BlockedTargetError(f"Disallowed URL scheme: {parts.scheme!r}")
    if parts.username is not None or parts.password is not None:
        raise BlockedTargetError("Embedded credentials in URL are forbidden")
    if not parts.hostname:
        raise BlockedTargetError("Missing hostname")

    host = parts.hostname.lower()
    try:
        port = parts.port if parts.port is not None else (80 if scheme == "http" else 443)
    except ValueError as exc:
        raise BlockedTargetError("Invalid port in URL") from exc
    if port <= 0:
        raise BlockedTargetError("Invalid port in URL")

    ips = resolver(host)
    if not ips:
        raise BlockedTargetError(f"DNS resolver returned no addresses for {host}")
    for ip_str in ips:
        _ensure_public_ip(ip_str)

    return ValidatedTarget(
        url=cleaned,
        host=host,
        port=port,
        resolved_ips=tuple(ips),
    )


def resolve_confined_path(
    base_dir: Path,
    rel_path: str,
    *,
    allowed_extensions: set[str] | None = None,
) -> Path:
    """Confine rel_path inside base_dir, rejecting null bytes, traversal, symlinks, and bad extensions."""
    if not rel_path or not rel_path.strip() or "\x00" in rel_path:
        raise ValueError("Invalid relative path")
    rel = Path(rel_path)
    if rel.is_absolute():
        raise ValueError("Absolute paths are forbidden")

    valid_exts = allowed_extensions if allowed_extensions is not None else _DEFAULT_EXTENSIONS
    if rel.suffix.lower() not in valid_exts:
        raise ValueError(f"Disallowed file extension: {rel.suffix!r}")

    resolved_base = base_dir.resolve()
    probe = resolved_base
    for part in rel.parts:
        probe = probe / part
        if probe.is_symlink():
            raise ValueError("Symlinks are forbidden inside confined directory")

    resolved_target = (resolved_base / rel).resolve()
    if resolved_target == resolved_base or not resolved_target.is_relative_to(resolved_base):
        raise ValueError("Path escapes base_dir")
    return resolved_target
