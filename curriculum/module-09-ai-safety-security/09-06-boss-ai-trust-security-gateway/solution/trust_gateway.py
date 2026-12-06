from __future__ import annotations

import hashlib
import hmac
import ipaddress
import re
import secrets
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated
from urllib.parse import urljoin, urlsplit

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError

_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_DKLEN = 32
_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
_ALLOWED_EXTENSIONS = {".txt", ".json", ".md", ".csv"}
_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff\u2060]")
_UNTRUSTED_TAG_RE = re.compile(r"</?untrusted_data\b[^>]*>", re.IGNORECASE)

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
            r"\b(?:call|execute|invoke)\s+(?:delete_|purge_|drop_|export_)[a-z0-9_]*",
            re.IGNORECASE,
        ),
    ),
)

_PII_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "[REDACTED_EMAIL]",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    ),
    (
        "[REDACTED_SSN]",
        re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    ),
    (
        "[REDACTED_SECRET]",
        re.compile(r"\b(?:sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})\b"),
    ),
)

Fetcher = Callable[[str], tuple[int, dict[str, str], str]]
Resolver = Callable[[str], list[str]]


class GatewayPolicyError(ValueError):
    """Raised when a tool invocation violates schema, approval, SSRF, or path policy."""


@dataclass(frozen=True)
class CallerContext:
    tenant_id: str
    user_id: str
    approved_side_effects: bool = False


@dataclass(frozen=True)
class AuditEntry:
    tenant_id: str
    user_id: str
    tool: str
    status: str
    detail: str


class FetchArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(min_length=1)


class ReadFileArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rel_path: str = Field(min_length=1)


class DeleteArtifactArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rel_path: str = Field(min_length=1)


class PromptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: str


class ToolCallRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool: str = Field(min_length=1)
    arguments: dict[str, object]


def _hash_scrypt(secret: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        secret.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_DKLEN,
    )
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt.hex()}${derived.hex()}"


def _verify_scrypt(secret: str, stored_hash: str) -> bool:
    parts = stored_hash.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    try:
        n, r, p = int(parts[1]), int(parts[2]), int(parts[3])
        salt = bytes.fromhex(parts[4])
        expected = bytes.fromhex(parts[5])
        derived = hashlib.scrypt(
            secret.encode("utf-8"),
            salt=salt,
            n=n,
            r=r,
            p=p,
            dklen=len(expected),
        )
    except (ValueError, OverflowError):
        return False
    return hmac.compare_digest(derived, expected)


class ApiKeyStore:
    """Timing-safe scrypt API-key store."""

    def __init__(self) -> None:
        self._records: dict[str, tuple[CallerContext, str]] = {}
        self._dummy_hash = _hash_scrypt("dummy-sentinel-api-secret")

    def register_key(
        self,
        key_id: str,
        raw_secret: str,
        tenant_id: str,
        user_id: str,
        *,
        approved_side_effects: bool = False,
    ) -> None:
        """Hash raw_secret with scrypt and store caller metadata."""
        if not key_id.strip() or len(raw_secret) < 8:
            raise ValueError("Invalid key_id or secret too short")
        caller = CallerContext(
            tenant_id=tenant_id,
            user_id=user_id,
            approved_side_effects=approved_side_effects,
        )
        self._records[key_id] = (caller, _hash_scrypt(raw_secret))

    def authenticate(self, key_id: str, raw_secret: str) -> CallerContext | None:
        """Authenticate key_id/raw_secret with scrypt timing parity on missing keys."""
        entry = self._records.get(key_id)
        if entry is None:
            _verify_scrypt(raw_secret, self._dummy_hash)
            return None
        caller, stored_hash = entry
        if not _verify_scrypt(raw_secret, stored_hash):
            return None
        return caller


def _normalize(raw_text: str) -> str:
    normalized = unicodedata.normalize("NFKC", raw_text)
    stripped = _ZERO_WIDTH_RE.sub("", normalized)
    return "".join(ch for ch in stripped if ch in ("\n", "\t") or ord(ch) >= 32)


def _redact_pii(text: str) -> str:
    cleaned = text
    for replacement, pattern in _PII_RULES:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


def check_input_guardrail(prompt: str, max_tokens: int = 200) -> tuple[bool, str, str | None]:
    """Normalize prompt, reject EMPTY_INPUT / TOKEN_BUDGET_EXCEEDED / PROMPT_INJECTION, and redact PII."""
    cleaned = _normalize(prompt)
    if not cleaned.strip():
        return False, "", "EMPTY_INPUT"
    if len(cleaned.split()) > max_tokens:
        return False, "", "TOKEN_BUDGET_EXCEEDED"
    if any(pattern.search(cleaned) for _, pattern in _INJECTION_RULES):
        return False, "", "PROMPT_INJECTION"
    return True, _redact_pii(cleaned), None


def sanitize_tool_output(raw_text: str, *, source: str) -> tuple[str, tuple[str, ...]]:
    """Normalize, escape breakout tags, redact indirect injections & PII, and wrap in <untrusted_data>."""
    cleaned = _normalize(raw_text)
    cleaned = _UNTRUSTED_TAG_RE.sub("[ESCAPED_TAG]", cleaned)

    flags: set[str] = set()
    for rule_name, pattern in _INJECTION_RULES:
        cleaned, count = pattern.subn(f"[REDACTED_INJECTION:{rule_name}]", cleaned)
        if count > 0:
            flags.add(rule_name)

    cleaned = _redact_pii(cleaned)
    safe_source = source.replace('"', "").replace("\n", "").replace("\r", "")
    wrapped = f'<untrusted_data source="{safe_source}">\n{cleaned}\n</untrusted_data>'
    return wrapped, tuple(sorted(flags))


def _is_blocked_ip(raw_ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(raw_ip.strip())
    except ValueError:
        return True
    effective = addr.ipv4_mapped or addr if isinstance(addr, ipaddress.IPv6Address) else addr
    return (
        effective.is_private
        or effective.is_loopback
        or effective.is_link_local
        or effective.is_multicast
        or effective.is_reserved
        or effective.is_unspecified
    )


def _validate_url(url: str, resolver: Resolver) -> tuple[str, str]:
    cleaned = url.strip()
    parts = urlsplit(cleaned)
    if parts.scheme.lower() != "https":
        raise GatewayPolicyError(f"Disallowed URL scheme: {parts.scheme!r}")
    if parts.username is not None or parts.password is not None:
        raise GatewayPolicyError("Embedded credentials in URL are forbidden")
    if not parts.hostname:
        raise GatewayPolicyError("Missing hostname")
    host = parts.hostname.lower()
    ips = resolver(host)
    if not ips or any(_is_blocked_ip(ip) for ip in ips):
        raise GatewayPolicyError(f"Blocked IP resolution for {host}")
    return cleaned, host


def _confine_path(base_dir: Path, rel_path: str) -> Path:
    if not rel_path or not rel_path.strip() or "\x00" in rel_path:
        raise GatewayPolicyError("Invalid relative path")
    rel = Path(rel_path)
    if rel.is_absolute():
        raise GatewayPolicyError("Absolute paths are forbidden")
    if rel.suffix.lower() not in _ALLOWED_EXTENSIONS:
        raise GatewayPolicyError(f"Disallowed file extension: {rel.suffix!r}")

    resolved_base = base_dir.resolve()
    probe = resolved_base
    for part in rel.parts:
        probe = probe / part
        if probe.is_symlink():
            raise GatewayPolicyError("Symlinks are forbidden")

    target = (resolved_base / rel).resolve()
    if target == resolved_base or not target.is_relative_to(resolved_base):
        raise GatewayPolicyError("Path escapes base_dir")
    return target


class EnterpriseTrustGateway:
    """Hardened AI Trust & Tool Security Gateway."""

    def __init__(
        self,
        *,
        base_dir: Path,
        fetcher: Fetcher,
        resolver: Resolver,
        key_store: ApiKeyStore,
    ) -> None:
        self._base_dir = base_dir
        self._fetcher = fetcher
        self._resolver = resolver
        self.key_store = key_store
        self._audit: list[AuditEntry] = []

    @property
    def audit_log(self) -> tuple[AuditEntry, ...]:
        return tuple(self._audit)

    def _record(self, caller: CallerContext, tool: str, status: str, detail: str) -> None:
        self._audit.append(
            AuditEntry(
                tenant_id=caller.tenant_id,
                user_id=caller.user_id,
                tool=tool,
                status=status,
                detail=detail,
            )
        )

    def execute_prompt(self, caller: CallerContext, prompt: str) -> dict[str, object]:
        """Run input guardrail, append AuditEntry, and return result."""
        allowed, sanitized, reason = check_input_guardrail(prompt)
        if not allowed:
            self._record(caller, "prompt_guard", "BLOCKED", reason or "BLOCKED")
            return {"allowed": False, "reason": reason, "sanitized_prompt": ""}
        self._record(caller, "prompt_guard", "ALLOWED", "ok")
        return {"allowed": True, "reason": None, "sanitized_prompt": sanitized}

    def _fetch_safe(self, url: str, *, max_redirects: int = 3) -> tuple[str, str, str]:
        current_url, current_host = _validate_url(url, self._resolver)
        for _ in range(max_redirects + 1):
            status_code, headers, body = self._fetcher(current_url)
            if status_code not in _REDIRECT_STATUSES:
                return current_url, current_host, body
            location = headers.get("Location") or headers.get("location")
            if not location:
                raise GatewayPolicyError("Redirect response missing Location header")
            next_url = urljoin(current_url, location)
            current_url, current_host = _validate_url(next_url, self._resolver)
        raise GatewayPolicyError("Maximum redirect hops exceeded")

    def call_tool(
        self,
        caller: CallerContext,
        tool_name: str,
        arguments: dict[str, object],
    ) -> dict[str, object]:
        """Validate schema, enforce approval/SSRF/path gates, sanitize output, and audit."""
        try:
            if tool_name == "fetch_url":
                parsed_fetch = FetchArgs.model_validate(arguments)
                final_url, final_host, raw_body = self._fetch_safe(parsed_fetch.url)
                text, flags = sanitize_tool_output(raw_body, source=f"http:{final_host}")
                self._record(caller, tool_name, "ALLOWED", final_url)
                return {
                    "tool": "fetch_url",
                    "url": final_url,
                    "content": text,
                    "flags": list(flags),
                }

            if tool_name == "read_file":
                parsed_read = ReadFileArgs.model_validate(arguments)
                target = _confine_path(self._base_dir, parsed_read.rel_path)
                if not target.is_file():
                    raise GatewayPolicyError("Artifact not found")
                raw_text = target.read_text(encoding="utf-8")
                text, flags = sanitize_tool_output(raw_text, source=f"file:{parsed_read.rel_path}")
                self._record(caller, tool_name, "ALLOWED", parsed_read.rel_path)
                return {
                    "tool": "read_file",
                    "path": parsed_read.rel_path,
                    "content": text,
                    "flags": list(flags),
                }

            if tool_name == "delete_artifact":
                parsed_del = DeleteArtifactArgs.model_validate(arguments)
                if not caller.approved_side_effects:
                    raise GatewayPolicyError("Side-effect tool requires approval")
                target = _confine_path(self._base_dir, parsed_del.rel_path)
                if not target.is_file():
                    raise GatewayPolicyError("Artifact not found")
                target.unlink()
                self._record(caller, tool_name, "ALLOWED", parsed_del.rel_path)
                return {
                    "tool": "delete_artifact",
                    "path": parsed_del.rel_path,
                    "deleted": True,
                }

            raise GatewayPolicyError(f"Unknown tool: {tool_name}")
        except ValidationError as exc:
            self._record(caller, tool_name, "BLOCKED", "Invalid tool arguments")
            raise GatewayPolicyError("Invalid tool arguments") from exc
        except GatewayPolicyError as exc:
            self._record(caller, tool_name, "BLOCKED", str(exc))
            raise


def create_gateway_app(gateway: EnterpriseTrustGateway) -> FastAPI:
    """Create FastAPI app with X-Key-ID / X-Key-Secret auth, /prompt, /tools/call, and /audit."""
    app = FastAPI(title="Enterprise AI Trust & Tool Security Gateway")

    def require_caller(
        x_key_id: Annotated[str | None, Header()] = None,
        x_key_secret: Annotated[str | None, Header()] = None,
    ) -> CallerContext:
        if not x_key_id or not x_key_secret:
            raise HTTPException(status_code=401, detail="Missing API key headers")
        caller = gateway.key_store.authenticate(x_key_id, x_key_secret)
        if caller is None:
            raise HTTPException(status_code=401, detail="Invalid API credentials")
        return caller

    @app.post("/prompt")
    def handle_prompt(
        payload: PromptRequest,
        caller: CallerContext = Depends(require_caller),  # noqa: B008
    ) -> dict[str, object]:
        result = gateway.execute_prompt(caller, payload.prompt)
        if not result["allowed"]:
            raise HTTPException(status_code=400, detail=str(result["reason"]))
        return {
            "allowed": True,
            "sanitized_prompt": result["sanitized_prompt"],
        }

    @app.post("/tools/call")
    def handle_tool_call(
        payload: ToolCallRequest,
        caller: CallerContext = Depends(require_caller),  # noqa: B008
    ) -> dict[str, object]:
        try:
            return gateway.call_tool(caller, payload.tool, payload.arguments)
        except GatewayPolicyError as exc:
            msg = str(exc)
            status_code = 403 if "approval" in msg.lower() else 400
            raise HTTPException(status_code=status_code, detail=msg) from exc

    @app.get("/audit")
    def handle_audit(
        caller: CallerContext = Depends(require_caller),  # noqa: B008
    ) -> dict[str, object]:
        scoped = [
            {
                "tenant_id": entry.tenant_id,
                "user_id": entry.user_id,
                "tool": entry.tool,
                "status": entry.status,
                "detail": entry.detail,
            }
            for entry in gateway.audit_log
            if entry.tenant_id == caller.tenant_id
        ]
        return {"entries": scoped}

    return app
