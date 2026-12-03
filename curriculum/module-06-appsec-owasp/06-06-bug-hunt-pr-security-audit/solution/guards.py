from __future__ import annotations

import ipaddress
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urljoin, urlparse


class SecurityAuditError(ValueError):
    """Raised when an outbound URL or file path fails security validation."""


def _is_forbidden_ip(raw_ip: str) -> bool:
    addr = ipaddress.ip_address(raw_ip)
    effective = (
        addr.ipv4_mapped or addr if isinstance(addr, ipaddress.IPv6Address) else addr
    )
    return bool(
        effective.is_private
        or effective.is_loopback
        or effective.is_link_local
        or effective.is_reserved
        or effective.is_multicast
        or effective.is_unspecified
    )


def validate_outbound_url(url: str, resolver: Callable[[str], list[str]]) -> str:
    """Validate HTTPS URL and every resolved IP (including unwrapped IPv4-mapped IPv6)."""
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise SecurityAuditError(f"Unsupported or invalid URL: {url!r}")
    if parsed.username is not None or parsed.password is not None:
        raise SecurityAuditError("Embedded credentials in URL are forbidden")

    resolved_ips = resolver(parsed.hostname)
    if not resolved_ips:
        raise SecurityAuditError(f"No IPs resolved for host: {parsed.hostname}")

    for raw_ip in resolved_ips:
        try:
            if _is_forbidden_ip(raw_ip):
                raise SecurityAuditError(f"Blocked internal IP: {raw_ip}")
        except ValueError as exc:
            raise SecurityAuditError(f"Invalid resolved IP: {raw_ip}") from exc
    return url


def fetch_with_redirects(
    url: str,
    resolver: Callable[[str], list[str]],
    http_fetch: Callable[[str], tuple[int, dict[str, str], str]],
    *,
    max_hops: int = 3,
) -> str:
    """Fetch HTTPS URL re-validating every redirect Location hop against SSRF."""
    current = validate_outbound_url(url, resolver)
    for _ in range(max_hops + 1):
        status, headers, body = http_fetch(current)
        if status in {301, 302, 307, 308}:
            location = headers.get("Location") or headers.get("location")
            if not location:
                raise SecurityAuditError("Redirect missing Location header")
            next_url = urljoin(current, location)
            current = validate_outbound_url(next_url, resolver)
            continue
        return body
    raise SecurityAuditError("Too many redirects")


def resolve_report_file(base_dir: Path, rel_path: str) -> Path:
    """Confine resolved artifact path (and any symlinks) strictly inside base_dir."""
    if not rel_path or not rel_path.strip() or "\x00" in rel_path or Path(rel_path).is_absolute():
        raise SecurityAuditError("Path must be relative and non-empty")

    base_root = base_dir.resolve()
    target = (base_root / rel_path).resolve()
    if target == base_root or not target.is_relative_to(base_root):
        raise SecurityAuditError("Path escapes base_dir")
    return target
