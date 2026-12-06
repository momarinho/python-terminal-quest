from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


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
    """Hash secret with scrypt (n=16384, r=8, p=1, dklen=32).

    Returns 'scrypt$16384$8$1$<salt_hex>$<digest_hex>'.
    Raises ValueError if secret is blank / < 8 chars or explicit salt < 16 bytes.
    """
    raise NotImplementedError("Implement hash_secret")


def verify_secret(secret: str, stored_hash: str) -> bool:
    """Verify secret against stored scrypt hash via hmac.compare_digest; False on malformed input."""
    raise NotImplementedError("Implement verify_secret")


def authenticate_account(
    username: str,
    secret: str,
    account_hashes: dict[str, str],
    dummy_hash: str,
) -> bool:
    """Authenticate username with scrypt timing parity (runs verify_secret against dummy_hash if missing)."""
    raise NotImplementedError("Implement authenticate_account")


def get_tenant_record(
    records: dict[str, dict[str, str]],
    record_id: str,
    caller: CallerContext,
) -> TenantRecord:
    """Return TenantRecord owned by caller, or raise HTTPException(status_code=404, detail='Record not found')."""
    raise NotImplementedError("Implement get_tenant_record")


def validate_outbound_url(
    url: str,
    resolver: Callable[[str], list[str]],
    *,
    allow_http: bool = False,
) -> ValidatedTarget:
    """Validate scheme, no userinfo, valid port, and DNS-resolved public IPs (unwrapping ipv4_mapped).

    Raises BlockedTargetError on any violation (including 169.254.169.254 and ::ffff:169.254.169.254).
    """
    raise NotImplementedError("Implement validate_outbound_url")


def resolve_confined_path(
    base_dir: Path,
    rel_path: str,
    *,
    allowed_extensions: set[str] | None = None,
) -> Path:
    """Confine rel_path inside base_dir, rejecting null bytes, traversal, symlinks, and bad extensions."""
    raise NotImplementedError("Implement resolve_confined_path")
