#!/usr/bin/env python3
"""PreToolUse scope guard for Antigravity CLI run_command calls."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO_NAME = "python-terminal-quest"

BLOCKED_PATTERNS: tuple[tuple[str, str], ...] = (
    (
        r"\bgit\s+(?:checkout|switch)\s+(?:-b\s+\S+\s+)?main\b",
        "Blocked: do not switch to or branch off main directly; stay on v2-ai-agentic-platform.",
    ),
    (
        r"\bgit\s+push\b",
        "Blocked: git push is disabled during automated orchestration.",
    ),
    (
        r"\bgit\s+(?:branch\s+-[dDfM]|update-ref|reset\s+--hard)\b.*\bmain\b",
        "Blocked: modifying or resetting main is forbidden.",
    ),
    (
        r"java-terminal-quest",
        "Blocked: do not touch ~/Projects/java-terminal-quest from this workspace.",
    ),
    (
        r"\brm\s+-[a-zA-Z]*[rR][a-zA-Z]*[fF]\s+(?:/(?:\s|$)|~|\$HOME|\.\.)",
        "Blocked: destructive recursive delete outside workspace root.",
    ),
)


def _deny(reason: str) -> int:
    print(json.dumps({"decision": "deny", "reason": reason}))
    return 0


def _allow() -> int:
    print(json.dumps({"decision": "allow"}))
    return 0


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError as exc:
        return _deny(f"Invalid PreToolUse stdin JSON: {exc}")

    tool_call = payload.get("toolCall") or {}
    if tool_call.get("name") != "run_command":
        return _allow()

    cwd = str(payload.get("cwd") or "")
    if cwd:
        resolved_parts = Path(cwd).parts
        if REPO_NAME not in resolved_parts:
            return _deny(f"Blocked: command cwd '{cwd}' is outside {REPO_NAME}.")

    cmd = str((tool_call.get("args") or {}).get("CommandLine") or "")
    for pattern, reason in BLOCKED_PATTERNS:
        if re.search(pattern, cmd):
            return _deny(reason)

    return _allow()


if __name__ == "__main__":
    raise SystemExit(main())
