import ipaddress
from collections.abc import Callable
from urllib.parse import urlsplit


def pin_webhook_url(
    url: str,
    resolver: Callable[[str], list[str]],
    *,
    allow_http: bool = False,
) -> tuple[str, str]:
    """Validate HTTPS webhook URL and return (cleaned_url, pinned_ip), blocking private/mapped IPs."""
    cleaned = url.strip()
    parts = urlsplit(cleaned)
    scheme = parts.scheme.lower()
    allowed = {"https", "http"} if allow_http else {"https"}
    if scheme not in allowed or not parts.hostname:
        raise ValueError("Invalid webhook scheme or hostname")
    if parts.username is not None or parts.password is not None:
        raise ValueError("Embedded credentials in webhook URL are forbidden")

    host = parts.hostname.lower()
    ips = resolver(host)
    if not ips:
        raise ValueError(f"Empty DNS resolution for {host}")

    pinned_ip: str | None = None
    for raw_ip in ips:
        addr = ipaddress.ip_address(raw_ip.strip())
        eff = addr.ipv4_mapped or addr if isinstance(addr, ipaddress.IPv6Address) else addr
        if (
            eff.is_private
            or eff.is_loopback
            or eff.is_link_local
            or eff.is_multicast
            or eff.is_reserved
            or eff.is_unspecified
        ):
            raise ValueError(f"Blocked forbidden resolved IP: {raw_ip}")
        if pinned_ip is None:
            pinned_ip = str(addr)
    if pinned_ip is None:
        raise ValueError(f"Empty DNS resolution for {host}")
    return cleaned, pinned_ip


def validate_webhook_url(
    url: str,
    resolver: Callable[[str], list[str]],
    *,
    allow_http: bool = False,
) -> str:
    """Validate HTTPS webhook URL and block private/loopback/metadata/IPv4-mapped IPv6 IPs with ValueError."""
    cleaned, _ = pin_webhook_url(url, resolver, allow_http=allow_http)
    return cleaned
