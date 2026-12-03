from __future__ import annotations

import ipaddress
import os
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urljoin, urlparse


class SecurityAuditError(ValueError):
    """Raised when an outbound URL or file path fails security validation."""


def validate_outbound_url(url: str, resolver: Callable[[str], list[str]]) -> str:
    """Validate URL scheme and resolved IPs (buggy: misses IPv4-mapped IPv6)."""
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise SecurityAuditError(f"Unsupported or invalid URL: {url!r}")

    for raw_ip in resolver(parsed.hostname):
        addr = ipaddress.ip_address(raw_ip)
        if addr.is_private or addr.is_loopback or addr.is_link_local:
            raise SecurityAuditError(f"Blocked internal IP: {raw_ip}")
    return url


def fetch_with_redirects(
    url: str,
    resolver: Callable[[str], list[str]],
    http_fetch: Callable[[str], tuple[int, dict[str, str], str]],
    *,
    max_hops: int = 3,
) -> str:
    """Fetch URL following redirects (buggy: never re-validates redirect Location hops)."""
    current = validate_outbound_url(url, resolver)
    for _ in range(max_hops + 1):
        status, headers, body = http_fetch(current)
        if status in {301, 302, 307, 308}:
            location = headers.get("Location") or headers.get("location")
            if not location:
                raise SecurityAuditError("Redirect missing Location header")
            current = urljoin(current, location)
            continue
        return body
    raise SecurityAuditError("Too many redirects")


def resolve_report_file(base_dir: Path, rel_path: str) -> Path:
    """Resolve artifact path (buggy: naive normpath + startswith permits symlinks & prefix siblings)."""
    if not rel_path or os.path.isabs(rel_path):
        raise SecurityAuditError("Path must be relative and non-empty")
    normalized = os.path.normpath(os.path.join(str(base_dir), rel_path))
    if not normalized.startswith(str(base_dir)):
        raise SecurityAuditError("Path escapes base_dir")
    return Path(normalized)
