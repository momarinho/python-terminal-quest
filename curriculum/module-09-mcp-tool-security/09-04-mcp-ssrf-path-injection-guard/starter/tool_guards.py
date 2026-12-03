from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path


class SecurityGuardError(ValueError):
    """Raised when an MCP tool input or target violates security boundaries."""


@dataclass(frozen=True)
class SafeHttpTarget:
    url: str
    host: str
    port: int
    resolved_ips: tuple[str, ...]


@dataclass(frozen=True)
class SanitizedOutput:
    text: str
    redacted_count: int
    flags: tuple[str, ...]


def sanitize_tool_output(raw_text: str, *, source: str = "external") -> SanitizedOutput:
    raise NotImplementedError("Implement sanitize_tool_output")


def validate_http_target(
    url: str,
    resolver: Callable[[str], list[str]],
    *,
    allow_http: bool = False,
) -> SafeHttpTarget:
    raise NotImplementedError("Implement validate_http_target")


def safe_http_fetch(
    url: str,
    *,
    resolver: Callable[[str], list[str]],
    fetcher: Callable[[str], tuple[int, str | None, str]],
    allow_http: bool = False,
    max_redirects: int = 3,
    max_bytes: int = 16_384,
) -> SanitizedOutput:
    raise NotImplementedError("Implement safe_http_fetch")


def read_confined_file(
    base_dir: Path,
    relative_path: str,
    *,
    allowed_extensions: frozenset[str] = frozenset({".txt", ".md", ".json"}),
    max_bytes: int = 16_384,
) -> SanitizedOutput:
    raise NotImplementedError("Implement read_confined_file")
