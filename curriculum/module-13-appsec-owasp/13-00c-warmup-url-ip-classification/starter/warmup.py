import ipaddress  # noqa: F401
from urllib.parse import urlsplit  # noqa: F401


def parse_https_host(url: str) -> str:
    """Return lowercase hostname for strict HTTPS URL without userinfo; raise ValueError otherwise."""
    return ""


def is_restricted_ip(ip_str: str) -> bool:
    """Return True for private/loopback/link-local/multicast/reserved/unspecified or mapped IPv6; raise ValueError if invalid IP."""
    return False
