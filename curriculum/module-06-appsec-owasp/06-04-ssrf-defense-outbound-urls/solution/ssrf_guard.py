from __future__ import annotations

import ipaddress
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

_REDIRECT_STATUSES = {301, 302, 303, 307, 308}


class BlockedTargetError(ValueError):
    """Raised when an outbound URL or redirect hop violates SSRF policy."""


@dataclass(frozen=True)
class ValidatedTarget:
    url: str
    host: str
    port: int
    resolved_ips: tuple[str, ...]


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
    """Validate scheme, absence of URL credentials, and all DNS-resolved IPs (offline via resolver)."""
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


def resolve_redirect_chain(
    start_url: str,
    fetcher: Callable[[str], tuple[int, str | None]],
    resolver: Callable[[str], list[str]],
    *,
    allow_http: bool = False,
    max_redirects: int = 3,
) -> ValidatedTarget:
    """Validate start_url and re-validate every redirect hop before fetching, up to max_redirects."""
    target = validate_outbound_url(start_url, resolver, allow_http=allow_http)
    redirects = 0
    while True:
        status_code, location = fetcher(target.url)
        if status_code not in _REDIRECT_STATUSES:
            return target
        if redirects >= max_redirects:
            raise BlockedTargetError("Maximum redirect hops exceeded")
        if not location or not location.strip():
            raise BlockedTargetError("Redirect response missing Location header")
        next_url = urljoin(target.url, location.strip())
        target = validate_outbound_url(next_url, resolver, allow_http=allow_http)
        redirects += 1
