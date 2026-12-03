from __future__ import annotations

import ipaddress  # noqa: F401
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit  # noqa: F401


class BlockedTargetError(ValueError):
    """Raised when an outbound URL or redirect hop violates SSRF policy."""


@dataclass(frozen=True)
class ValidatedTarget:
    url: str
    host: str
    port: int
    resolved_ips: tuple[str, ...]


def validate_outbound_url(
    url: str,
    resolver: Callable[[str], list[str]],
    *,
    allow_http: bool = False,
) -> ValidatedTarget:
    """Validate scheme, absence of URL credentials, and all DNS-resolved IPs (offline via resolver)."""
    raise BlockedTargetError("Implement validate_outbound_url")


def resolve_redirect_chain(
    start_url: str,
    fetcher: Callable[[str], tuple[int, str | None]],
    resolver: Callable[[str], list[str]],
    *,
    allow_http: bool = False,
    max_redirects: int = 3,
) -> ValidatedTarget:
    """Validate start_url and re-validate every redirect hop before fetching, up to max_redirects."""
    raise BlockedTargetError("Implement resolve_redirect_chain")
