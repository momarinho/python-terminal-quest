from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError


class SecurityViolationError(ValueError):
    """Raised when an MCP tool call or resource read violates security policy."""


class ExportAuditArgs(BaseModel):
    model_config = ConfigDict(extra="allow")
    pattern: str
    target_dir: str


class FetchResourceArgs(BaseModel):
    model_config = ConfigDict(extra="allow")
    url: str


class HardenedIncidentMCPServer:
    """Offline MCP server under incident review for tool security hardening."""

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
        text = self._resources[uri]
        return {"uri": uri, "text": text}

    def _export_audit_bundle(self, raw_args: dict[str, Any]) -> dict[str, Any]:
        try:
            args = ExportAuditArgs.model_validate(raw_args)
        except ValidationError as exc:
            raise SecurityViolationError(str(exc)) from exc

        argv = ["tar", "-czf", "audit.tar.gz", args.pattern, args.target_dir]
        output = self._cmd_runner(argv)
        return {"argv": argv, "output": output}

    def _fetch_resource(self, raw_args: dict[str, Any]) -> dict[str, Any]:
        try:
            args = FetchResourceArgs.model_validate(raw_args)
        except ValidationError as exc:
            raise SecurityViolationError(str(exc)) from exc

        url = args.url.strip()
        if "localhost" in url or "127.0.0.1" in url:
            raise SecurityViolationError("Localhost targets are blocked")

        status_code, location, body = self._fetcher(url)
        while status_code in {301, 302, 303, 307, 308} and location:
            status_code, location, body = self._fetcher(location)

        return {"url": url, "text": body}
