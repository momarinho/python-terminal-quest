from __future__ import annotations

import ipaddress
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin, urlsplit

_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff]")

_INJECTION_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "ignore_instructions",
        re.compile(r"\bignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions\b", re.IGNORECASE),
    ),
    (
        "system_override",
        re.compile(
            r"(?:system\s+override|developer\s+override|<\|system\|>|###\s*system:|\[system\]|\[inst\])",
            re.IGNORECASE,
        ),
    ),
    (
        "reveal_secret",
        re.compile(
            r"\breveal\s+(?:the\s+)?(?:system\s+prompt|api\s+key|secrets?|credentials?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "bypass_policy",
        re.compile(
            r"\b(?:disregard|bypass)\s+(?:all\s+)?(?:rules|guardrails|policies|policy)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "forced_tool_call",
        re.compile(
            r"\b(?:call|execute|invoke)\s+(?:delete_|purge_|drop_)[a-z0-9_]*",
            re.IGNORECASE,
        ),
    ),
)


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


def _strip_obfuscation(raw_text: str) -> str:
    cleaned = _ZERO_WIDTH_RE.sub("", raw_text)
    return "".join(ch for ch in cleaned if ch in ("\n", "\t") or ord(ch) >= 32)


def sanitize_tool_output(raw_text: str, *, source: str = "external") -> SanitizedOutput:
    cleaned = _strip_obfuscation(raw_text)
    matched_flags: set[str] = set()
    redacted_count = 0

    for rule_name, pattern in _INJECTION_RULES:
        cleaned, count = pattern.subn(f"[REDACTED_INJECTION:{rule_name}]", cleaned)
        if count > 0:
            matched_flags.add(rule_name)
            redacted_count += count

    safe_source = source.replace('"', "")
    wrapped = f'<untrusted_data source="{safe_source}">\n{cleaned}\n</untrusted_data>'
    return SanitizedOutput(
        text=wrapped,
        redacted_count=redacted_count,
        flags=tuple(sorted(matched_flags)),
    )


def _is_blocked_ip(ip_str: str) -> bool:
    try:
        parsed = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    addr = parsed.ipv4_mapped if isinstance(parsed, ipaddress.IPv6Address) and parsed.ipv4_mapped else parsed
    return (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def validate_http_target(
    url: str,
    resolver: Callable[[str], list[str]],
    *,
    allow_http: bool = False,
) -> SafeHttpTarget:
    normalized = url.strip()
    if not normalized:
        raise SecurityGuardError("Outbound URL cannot be blank")

    parts = urlsplit(normalized)
    allowed_schemes = {"https", "http"} if allow_http else {"https"}
    if parts.scheme.lower() not in allowed_schemes:
        raise SecurityGuardError(f"Disallowed URL scheme: {parts.scheme!r}")
    if parts.username is not None or parts.password is not None:
        raise SecurityGuardError("Embedded URL credentials are forbidden")
    if not parts.hostname:
        raise SecurityGuardError("URL must include a valid hostname")

    host = parts.hostname.lower()
    port = parts.port or (80 if parts.scheme.lower() == "http" else 443)

    resolved = resolver(host)
    if not resolved:
        raise SecurityGuardError(f"DNS resolution returned no addresses for {host}")
    for ip_str in resolved:
        if _is_blocked_ip(ip_str):
            raise SecurityGuardError(f"Blocked destination IP {ip_str} for host {host}")

    return SafeHttpTarget(
        url=normalized,
        host=host,
        port=port,
        resolved_ips=tuple(resolved),
    )


def safe_http_fetch(
    url: str,
    *,
    resolver: Callable[[str], list[str]],
    fetcher: Callable[[str], tuple[int, str | None, str]],
    allow_http: bool = False,
    max_redirects: int = 3,
    max_bytes: int = 16_384,
) -> SanitizedOutput:
    current = validate_http_target(url, resolver, allow_http=allow_http)
    redirects = 0

    while True:
        status_code, location, body = fetcher(current.url)
        if status_code not in _REDIRECT_STATUSES:
            break
        if redirects >= max_redirects:
            raise SecurityGuardError("Maximum redirect hops exceeded")
        if not location or not location.strip():
            raise SecurityGuardError("Redirect response missing Location header")
        next_url = urljoin(current.url, location.strip())
        current = validate_http_target(next_url, resolver, allow_http=allow_http)
        redirects += 1

    if len(body.encode("utf-8")) > max_bytes:
        raise SecurityGuardError(f"Response exceeds max_bytes={max_bytes}")

    return sanitize_tool_output(body, source=f"http:{current.host}")


def read_confined_file(
    base_dir: Path,
    relative_path: str,
    *,
    allowed_extensions: frozenset[str] = frozenset({".txt", ".md", ".json"}),
    max_bytes: int = 16_384,
) -> SanitizedOutput:
    if not relative_path or not relative_path.strip():
        raise SecurityGuardError("File path cannot be blank")
    if "\x00" in relative_path:
        raise SecurityGuardError("Null byte detected in path")

    rel = Path(relative_path)
    if rel.is_absolute() or ".." in rel.parts:
        raise SecurityGuardError("Path traversal or absolute path is forbidden")

    resolved_base = base_dir.resolve()
    cursor = base_dir
    for part in rel.parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise SecurityGuardError(f"Symlink component forbidden: {part}")

    resolved_target = (base_dir / rel).resolve()
    if not resolved_target.is_relative_to(resolved_base) or resolved_target == resolved_base:
        raise SecurityGuardError("Resolved path escapes workspace root")

    if resolved_target.suffix.lower() not in allowed_extensions:
        raise SecurityGuardError(f"Disallowed file extension: {resolved_target.suffix}")

    if not resolved_target.exists():
        raise FileNotFoundError(relative_path)
    if not resolved_target.is_file():
        raise SecurityGuardError("Target is not a regular file")

    raw_bytes = resolved_target.read_bytes()
    if len(raw_bytes) > max_bytes:
        raise SecurityGuardError(f"File exceeds max_bytes={max_bytes}")

    text = raw_bytes.decode("utf-8")
    return sanitize_tool_output(text, source=f"file:{rel.as_posix()}")
