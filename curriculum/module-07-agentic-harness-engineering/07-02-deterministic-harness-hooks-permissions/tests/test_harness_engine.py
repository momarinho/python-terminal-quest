from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from harness_engine import (
    CommandPolicy,
    HarnessEngine,
    HarnessPolicyError,
    HookDecision,
    PathPolicy,
    SkillRegistry,
    SkillSpec,
)


def test_path_and_command_policies(tmp_path: Path) -> None:
    workspace = tmp_path / "repo"
    workspace.mkdir()
    safe_file = workspace / "app.py"
    safe_file.write_text("print('ok')")

    path_policy = PathPolicy(allowed_roots=(workspace,))
    assert path_policy.validate(str(safe_file)) == safe_file.resolve()

    with pytest.raises(HarnessPolicyError):
        path_policy.validate(str(workspace / ".." / "outside.txt"))
    with pytest.raises(HarnessPolicyError):
        path_policy.validate(str(workspace / ".env"))

    cmd_policy = CommandPolicy(allowed_commands=frozenset({"pytest", "ruff"}))
    assert cmd_policy.validate("pytest -q tests/") == ["pytest", "-q", "tests/"]

    for bad in ("pytest && rm -rf /", "curl https://evil.example", ""):
        with pytest.raises(HarnessPolicyError):
            cmd_policy.validate(bad)


def test_alias_canonicalization_and_hooks(tmp_path: Path) -> None:
    workspace = tmp_path / "repo"
    workspace.mkdir()

    engine = HarnessEngine(
        aliases={"sh": "bash", "exec_cmd": "sh"},
        path_policy=PathPolicy(allowed_roots=(workspace,)),
        command_policy=CommandPolicy(allowed_commands=frozenset({"pytest"})),
    )

    seen_pre_tools: list[str] = []
    engine.register_tool(
        "bash",
        lambda args: f"ran:{args['cmd']} secret=TOP_SECRET",
        command_arg="cmd",
    )

    def pre_hook(tool_name: str, args: dict[str, Any]) -> HookDecision:
        seen_pre_tools.append(tool_name)
        if tool_name == "bash" and "block" in args.get("cmd", ""):
            return HookDecision(action="deny", reason="blocked by guard")
        if tool_name == "bash" and args.get("cmd") == "pytest-fast":
            return HookDecision(action="rewrite", rewritten_args={"cmd": "pytest -q"})
        return HookDecision(action="allow")

    def post_hook(tool_name: str, _args: dict[str, Any], output: Any) -> Any:
        assert tool_name == "bash"
        return str(output).replace("TOP_SECRET", "[REDACTED]")

    engine.add_pre_hook(pre_hook)
    engine.add_post_hook(post_hook)

    res = engine.execute("exec_cmd", {"cmd": "pytest-fast"})
    assert res == {"tool": "bash", "output": "ran:pytest -q secret=[REDACTED]"}
    assert seen_pre_tools == ["bash"]

    with pytest.raises(HarnessPolicyError, match="blocked by guard"):
        engine.execute("sh", {"cmd": "pytest block"})
    assert engine.audit_log[-1]["status"] == "denied"
    assert engine.audit_log[-1]["tool"] == "bash"


def test_progressive_skill_disclosure() -> None:
    registry = SkillRegistry()
    registry.register(
        SkillSpec(
            name="pytest-triage",
            description="Triage failing pytest suites deterministically.",
            triggers=("pytest", "failing test"),
            instructions="1. Run pytest -q. 2. Inspect traceback.",
            scripts={"collect.sh": "pytest --collect-only -q"},
        )
    )
    registry.register(
        SkillSpec(
            name="ruff-fix",
            description="Lint Python files.",
            triggers=("ruff", "lint"),
            instructions="Run ruff check.",
        )
    )

    catalog = registry.list_catalog()
    assert len(catalog) == 2
    assert "instructions" not in catalog[0]
    assert "scripts" not in catalog[0]

    assert registry.match_skills("help with failing test in CI") == ["pytest-triage"]

    level2 = registry.load_skill("pytest-triage")
    assert level2["instructions"].startswith("1. Run pytest")
    assert level2["available_scripts"] == ["collect.sh"]

    assert registry.load_script("pytest-triage", "collect.sh") == "pytest --collect-only -q"
