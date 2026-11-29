import ipaddress  # noqa: F401
from collections.abc import Callable
from urllib.parse import urlsplit  # noqa: F401


def validate_webhook_url(
    url: str,
    resolver: Callable[[str], list[str]],
    *,
    allow_http: bool = False,
) -> str:
    """Validate HTTPS webhook URL and block private/loopback/metadata/IPv4-mapped IPv6 IPs with ValueError."""
    raise ValueError("Implement validate_webhook_url")
