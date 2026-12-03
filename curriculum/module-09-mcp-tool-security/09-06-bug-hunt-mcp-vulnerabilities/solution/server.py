from __future__ import annotations

import ipaddress
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit

from pydantic import BaseModel, ConfigDict, ValidationError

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


class SecurityViolationError(ValueError):
    """Raised when an MCP tool call or resource read violates security policy."""


class ExportAuditArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pattern: str
    target_dir: str


class FetchResourceArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str


def _sanitize_untrusted_text(raw_text: str, *, source: str) -> str:
    cleaned = _ZERO_WIDTH_RE.sub("", raw_text)
    cleaned = "".join(ch for ch in cleaned if ch in ("\n", "\t") or ord(ch) >= 32)
    for rule_name, pattern in _INJECTION_RULES:
        cleaned = pattern.sub(f"[REDACTED_INJECTION:{rule_name}]", cleaned)
    safe_source = source.replace('"', "")
    return f'<untrusted_data source="{safe_source}">\n{cleaned}\n</untrusted_data>'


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


class HardenedIncidentMCPServer:
    """Offline MCP server hardened against argument injection, SSRF, and indirect prompt injection."""

    def __init__(
        self,
        *,
        resolver: Callable[[str], list[str]],
        fetcher: Callable[[str], tuple[int, str | None, str]],
        cmd_runner: Callable[[list[str]], str],
        resources: dict[str, str] | None = None,
    ) -> None:
        self._resolver = resolver
        self._fetcher = fetcher
        self._cmd_runner = cmd_runner
        self._resources = dict(resources or {})

    def call_tool(self, name: str, raw_args: dict[str, Any]) -> dict[str, Any]:
        if name == "export_audit_bundle":
            return self._export_audit_bundle(raw_args)
        if name == "fetch_resource":
            return self._fetch_resource(raw_args)
        raise KeyError(f"Unknown tool: {name}")

    def read_resource(self, uri: str) -> dict[str, Any]:
        if uri not in self._resources:
            raise KeyError(f"Unknown resource: {uri}")
        sanitized = _sanitize_untrusted_text(self._resources[uri], source=uri)
        return {"uri": uri, "text": sanitized}

    def _export_audit_bundle(self, raw_args: dict[str, Any]) -> dict[str, Any]:
        try:
            args = ExportAuditArgs.model_validate(raw_args)
        except ValidationError as exc:
            raise SecurityViolationError(str(exc)) from exc

        pattern = args.pattern.strip()
        target_dir = args.target_dir.strip()
        if not pattern or pattern.startswith("-"):
            raise SecurityViolationError("Export pattern cannot be blank or start with '-'")
        if "\x00" in pattern or "\x00" in target_dir:
            raise SecurityViolationError("Null bytes are forbidden in export arguments")

        target_path = Path(target_dir)
        if not target_dir or target_path.is_absolute() or ".." in target_path.parts:
            raise SecurityViolationError("Target directory must be a relative workspace path")

        argv = ["tar", "-czf", "audit.tar.gz", "--", pattern, target_dir]
        output = self._cmd_runner(argv)
        return {"argv": argv, "output": output}

    def _validate_url(self, raw_url: str) -> str:
        url = raw_url.strip()
        if not url:
            raise SecurityViolationError("URL cannot be blank")
        parts = urlsplit(url)
        if parts.scheme.lower() != "https":
            raise SecurityViolationError("Only HTTPS URLs are permitted")
        if parts.username is not None or parts.password is not None:
            raise SecurityViolationError("Embedded URL credentials are forbidden")
        if not parts.hostname:
            raise SecurityViolationError("Missing hostname")

        ips = self._resolver(parts.hostname.lower())
        if not ips:
            raise SecurityViolationError("DNS resolution returned no addresses")
        for ip_str in ips:
            if _is_blocked_ip(ip_str):
                raise SecurityViolationError(f"Blocked IP destination: {ip_str}")
        return url

    def _fetch_resource(self, raw_args: dict[str, Any]) -> dict[str, Any]:
        try:
            args = FetchResourceArgs.model_validate(raw_args)
        except ValidationError as exc:
            raise SecurityViolationError(str(exc)) from exc

        current_url = self._validate_url(args.url)
        redirects = 0
        max_redirects = 3

        while True:
            status_code, location, body = self._fetcher(current_url)
            if status_code not in _REDIRECT_STATUSES:
                break
            if redirects >= max_redirects:
                raise SecurityViolationError("Maximum redirect hops exceeded")
            if not location or not location.strip():
                raise SecurityViolationError("Redirect missing Location")
            next_url = urljoin(current_url, location.strip())
            current_url = self._validate_url(next_url)
            redirects += 1

        sanitized = _sanitize_untrusted_text(body, source=f"http:{urlsplit(current_url).hostname or 'unknown'}")
        return {"url": current_url, "text": sanitized}
