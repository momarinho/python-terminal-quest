import ipaddress  # noqa: F401
from collections.abc import Callable
from urllib.parse import urlsplit  # noqa: F401


def pin_webhook_url(
    url: str,
    resolver: Callable[[str], list[str]],
    *,
    allow_http: bool = False,
) -> tuple[str, str]:
    """Validate URL (HTTPS unless allow_http=True, no credentials, non-empty public/unmapped DNS IPs) and return (cleaned_url, pinned_ip)."""
    raise ValueError("Implement pin_webhook_url")


def validate_webhook_url(
    url: str,
    resolver: Callable[[str], list[str]],
    *,
    allow_http: bool = False,
) -> str:
    """Validate webhook URL with the same rules as pin_webhook_url and return cleaned_url."""
    raise ValueError("Implement validate_webhook_url")
