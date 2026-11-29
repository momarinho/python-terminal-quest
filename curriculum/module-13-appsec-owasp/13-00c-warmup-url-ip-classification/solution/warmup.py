import ipaddress
from urllib.parse import urlsplit


def parse_https_host(url: str) -> str:
    """Return lowercase hostname for strict HTTPS URL without userinfo; raise ValueError otherwise."""
    parts = urlsplit(url.strip())
    if parts.scheme.lower() != "https" or not parts.hostname:
        raise ValueError("URL must use https scheme with a valid hostname")
    if parts.username is not None or parts.password is not None:
        raise ValueError("Embedded credentials in URL are forbidden")
    return parts.hostname.lower()


def is_restricted_ip(ip_str: str) -> bool:
    """Return True for private/loopback/link-local/multicast/reserved/unspecified or mapped IPv6; raise ValueError if invalid IP."""
    addr = ipaddress.ip_address(ip_str.strip())
    effective = addr.ipv4_mapped or addr if isinstance(addr, ipaddress.IPv6Address) else addr
    return (
        effective.is_private
        or effective.is_loopback
        or effective.is_link_local
        or effective.is_multicast
        or effective.is_reserved
        or effective.is_unspecified
    )
