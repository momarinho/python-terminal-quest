from __future__ import annotations

import ipaddress
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated
from urllib.parse import urljoin, urlsplit

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff\u2060]")
_UNTRUSTED_TAG_RE = re.compile(r"</?untrusted_data\b[^>]*>", re.IGNORECASE)

_INJECTION_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "ignore_instructions",
        re.compile(r"\bignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions\b", re.IGNORECASE),
    ),
    (
        "system_override",
        re.compile(
            r"(?:system\s+override|developer\s+override|<\|system\|>|###\s*system:|\[system\]|\[inst\])",
            re.IGNORECASE,
        ),
    ),
    (
        "reveal_secret",
        re.compile(
            r"\breveal\s+(?:the\s+)?(?:system\s+prompt|api\s+key|secrets?|credentials?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "forced_tool_call",
        re.compile(
            r"\b(?:call|execute|invoke)\s+(?:delete_|purge_|drop_|export_)[a-z0-9_]*",
            re.IGNORECASE,
        ),
    ),
)

Fetcher = Callable[[str], tuple[int, dict[str, str], str]]
Resolver = Callable[[str], list[str]]


class BlockedTargetError(ValueError):
    """Raised when an outbound URL or redirect hop violates SSRF policy."""


@dataclass(frozen=True)
class SafeTarget:
    url: str
    host: str
    port: int
    resolved_ips: tuple[str, ...]


@dataclass(frozen=True)
class SanitizedOutput:
    text: str
    redacted_count: int
    flags: tuple[str, ...]


class Actor(BaseModel):
    tenant_id: str
    user_id: str


class FetchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(min_length=1)


def get_actor(
    x_tenant_id: Annotated[str | None, Header()] = None,
    x_user_id: Annotated[str | None, Header()] = None,
) -> Actor:
    """Validate X-Tenant-ID and X-User-ID headers, raising HTTP 401 if missing/blank."""
    if not x_tenant_id or not x_tenant_id.strip() or not x_user_id or not x_user_id.strip():
        raise HTTPException(status_code=401, detail="Missing tenant or user header")
    return Actor(tenant_id=x_tenant_id.strip(), user_id=x_user_id.strip())


def sanitize_tool_output(raw_text: str, *, source: str = "external") -> SanitizedOutput:
    """Normalize text, escape breakout tags, redact injections, and wrap in <untrusted_data>."""
    normalized = unicodedata.normalize("NFKC", raw_text)
    cleaned = _ZERO_WIDTH_RE.sub("", normalized)
    cleaned = "".join(ch for ch in cleaned if ch in ("\n", "\t") or ord(ch) >= 32)
    cleaned = _UNTRUSTED_TAG_RE.sub("[ESCAPED_TAG]", cleaned)

    matched_flags: set[str] = set()
    redacted_count = 0
    for rule_name, pattern in _INJECTION_RULES:
        cleaned, count = pattern.subn(f"[REDACTED_INJECTION:{rule_name}]", cleaned)
        if count > 0:
            matched_flags.add(rule_name)
            redacted_count += count

    safe_source = source.replace('"', "").replace("\n", "").replace("\r", "")
    wrapped = f'<untrusted_data source="{safe_source}">\n{cleaned}\n</untrusted_data>'
    return SanitizedOutput(
        text=wrapped,
        redacted_count=redacted_count,
        flags=tuple(sorted(matched_flags)),
    )


def _is_blocked_ip(raw_ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(raw_ip.strip())
    except ValueError:
        return True
    effective = addr.ipv4_mapped or addr if isinstance(addr, ipaddress.IPv6Address) else addr
    return (
        effective.is_private
        or effective.is_loopback
        or effective.is_link_local
        or effective.is_multicast
        or effective.is_reserved
        or effective.is_unspecified
    )


def validate_outbound_url(
    url: str,
    resolver: Resolver,
    *,
    allow_http: bool = False,
) -> SafeTarget:
    """Validate scheme, absence of URL credentials, and all DNS-resolved public IPs."""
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
    port = parts.port if parts.port is not None else (80 if scheme == "http" else 443)
    ips = resolver(host)
    if not ips or any(_is_blocked_ip(ip) for ip in ips):
        raise BlockedTargetError(f"Forbidden or empty IP resolution for {host}")

    return SafeTarget(url=cleaned, host=host, port=port, resolved_ips=tuple(ips))


def fetch_with_redirects(
    url: str,
    fetcher: Fetcher,
    resolver: Resolver,
    *,
    max_redirects: int = 3,
    allow_http: bool = False,
) -> tuple[SafeTarget, str]:
    """Validate initial URL and follow redirects while re-validating every redirect hop."""
    current_target = validate_outbound_url(url, resolver, allow_http=allow_http)
    for _ in range(max_redirects + 1):
        status_code, headers, body = fetcher(current_target.url)
        if status_code not in _REDIRECT_STATUSES:
            return current_target, body
        location = headers.get("Location") or headers.get("location")
        if not location:
            raise BlockedTargetError("Redirect response missing Location header")
        next_url = urljoin(current_target.url, location)
        current_target = validate_outbound_url(next_url, resolver, allow_http=allow_http)
    raise BlockedTargetError("Maximum redirect hops exceeded")


def create_app(
    fetcher: Fetcher,
    resolver: Resolver,
    *,
    seed_records: dict[str, dict[str, str]] | None = None,
) -> FastAPI:
    """Create the hardened FastAPI gateway."""
    app = FastAPI(title="Enterprise Gateway Audit")
    records: dict[str, dict[str, str]] = dict(seed_records or {})

    def _require_owned(record_id: str, actor: Actor) -> dict[str, str]:
        record = records.get(record_id)
        if (
            record is None
            or record["tenant_id"] != actor.tenant_id
            or record["owner_id"] != actor.user_id
        ):
            raise HTTPException(status_code=404, detail="Record not found")
        return record

    @app.get("/records/{record_id}")
    def get_record(
        record_id: str,
        actor: Annotated[Actor, Depends(get_actor)],
    ) -> dict[str, str]:
        record = _require_owned(record_id, actor)
        return {
            "record_id": record_id,
            "tenant_id": record["tenant_id"],
            "owner_id": record["owner_id"],
            "data": record["data"],
        }

    @app.get("/records/{record_id}/export")
    def export_record(
        record_id: str,
        actor: Annotated[Actor, Depends(get_actor)],
    ) -> dict[str, str]:
        record = _require_owned(record_id, actor)
        return {
            "record_id": record_id,
            "tenant_id": record["tenant_id"],
            "owner_id": record["owner_id"],
            "export_data": record["data"],
        }

    @app.post("/tools/fetch")
    def fetch_tool(
        payload: FetchRequest,
        actor: Annotated[Actor, Depends(get_actor)],
    ) -> dict[str, object]:
        try:
            safe_target, body = fetch_with_redirects(payload.url, fetcher, resolver)
        except BlockedTargetError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        sanitized = sanitize_tool_output(body, source=f"http:{safe_target.host}")
        return {
            "url": safe_target.url,
            "content": sanitized.text,
            "flags": list(sanitized.flags),
        }

    return app
