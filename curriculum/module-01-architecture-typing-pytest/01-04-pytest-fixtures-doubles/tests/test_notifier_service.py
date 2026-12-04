from __future__ import annotations

import ast
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from doubles import FakeUserRepo, SpyEmailSender, StubTokenGenerator
from notifier_service import PasswordResetService

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]


def _is_pytest_fixture_decorator(dec: ast.expr) -> bool:
    target = dec.func if isinstance(dec, ast.Call) else dec
    if isinstance(target, ast.Name):
        return target.id == "fixture"
    if isinstance(target, ast.Attribute):
        return target.attr == "fixture"
    return False


def _is_parametrize_decorator(dec: ast.expr) -> bool:
    if not isinstance(dec, ast.Call):
        return False
    target = dec.func
    if isinstance(target, ast.Name):
        return target.id == "parametrize"
    if isinstance(target, ast.Attribute):
        return target.attr == "parametrize"
    return False


def _has_yield(fn: ast.FunctionDef) -> bool:
    return any(isinstance(node, ast.Yield | ast.YieldFrom) for node in ast.walk(fn))


def test_doubles_and_password_reset_service_behavior() -> None:
    repo = FakeUserRepo(["  Ana@ACME.dev "])
    assert repo.exists("ANA@acme.dev") is True
    assert repo.exists("ghost@acme.dev") is False

    token_calls = 0

    class CountingStub(StubTokenGenerator):
        def next_token(self) -> str:
            nonlocal token_calls
            token_calls += 1
            return super().next_token()

    tokens = CountingStub("tok-42")
    spy = SpyEmailSender()
    svc = PasswordResetService(repo, tokens, spy)

    assert svc.request_reset("ghost@acme.dev") is False
    assert svc.request_reset("   ") is False
    assert token_calls == 0
    assert spy.sent == []

    assert svc.request_reset("  ANA@acme.dev ") is True
    assert token_calls == 1
    assert spy.sent == [("ana@acme.dev", "tok-42")]

    spy.close()
    assert spy.closed is True
    assert spy.sent == []
    with pytest.raises(RuntimeError):
        spy.send("ana@acme.dev", "tok-42")


def test_learner_suite_uses_yield_fixture_and_parametrize_and_passes(tmp_path: Path) -> None:
    suite_path = WORKSPACE_ROOT / "test_reset_suite.py"
    assert suite_path.is_file(), "Missing test_reset_suite.py"

    tree = ast.parse(suite_path.read_text(encoding="utf-8"), filename=str(suite_path))
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)]

    yield_fixtures = [
        fn
        for fn in functions
        if any(_is_pytest_fixture_decorator(dec) for dec in fn.decorator_list) and _has_yield(fn)
    ]
    assert yield_fixtures, "test_reset_suite.py must define a @pytest.fixture using yield teardown"

    parametrized_tests = [
        fn
        for fn in functions
        if fn.name.startswith("test_")
        and any(_is_parametrize_decorator(dec) for dec in fn.decorator_list)
    ]
    assert parametrized_tests, (
        "test_reset_suite.py must use @pytest.mark.parametrize on a test_* function"
    )

    for filename in ("doubles.py", "notifier_service.py", "test_reset_suite.py"):
        shutil.copy2(WORKSPACE_ROOT / filename, tmp_path / filename)

    teardown_log = tmp_path / "teardown_count.txt"
    (tmp_path / "conftest.py").write_text(
        "from pathlib import Path\n"
        "from doubles import SpyEmailSender\n\n"
        "_orig_close = SpyEmailSender.close\n\n"
        "def _tracked_close(self):\n"
        "    with Path('teardown_count.txt').open('a', encoding='utf-8') as fh:\n"
        "        fh.write('closed\\n')\n"
        "    return _orig_close(self)\n\n"
        "SpyEmailSender.close = _tracked_close\n",
        encoding="utf-8",
    )

    junit_xml = tmp_path / "suite-junit.xml"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            f"--junitxml={junit_xml}",
            "test_reset_suite.py",
        ],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(tmp_path)},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert proc.returncode == 0, f"test_reset_suite.py failed:\n{proc.stdout}\n{proc.stderr}"

    root = ET.parse(junit_xml).getroot()
    cases = root.findall(".//testcase")
    assert len(cases) >= 3, f"Expected >= 3 parametrized test executions, got {len(cases)}"
    assert teardown_log.is_file(), "Fixture yield teardown did not call SpyEmailSender.close()"
    close_count = len(teardown_log.read_text(encoding="utf-8").splitlines())
    assert close_count >= len(cases), (
        f"Expected SpyEmailSender.close() on teardown for each case ({len(cases)}), got {close_count}"
    )


def test_learner_suite_catches_service_regressions(tmp_path: Path) -> None:
    mutants: dict[str, str] = {
        "emails_unknown": (
            "from typing import Protocol\n"
            "class UserRepo(Protocol):\n"
            "    def exists(self, email: str) -> bool: ...\n"
            "class TokenGenerator(Protocol):\n"
            "    def next_token(self) -> str: ...\n"
            "class EmailSender(Protocol):\n"
            "    def send(self, to: str, token: str) -> None: ...\n"
            "class PasswordResetService:\n"
            "    def __init__(self, users: UserRepo, tokens: TokenGenerator, mailer: EmailSender) -> None:\n"
            "        self.users, self.tokens, self.mailer = users, tokens, mailer\n"
            "    def request_reset(self, email: str) -> bool:\n"
            "        normalized = email.strip().lower()\n"
            "        if not normalized:\n"
            "            return False\n"
            "        self.mailer.send(normalized, self.tokens.next_token())\n"
            "        return True\n"
        ),
        "skips_normalization": (
            "from typing import Protocol\n"
            "class UserRepo(Protocol):\n"
            "    def exists(self, email: str) -> bool: ...\n"
            "class TokenGenerator(Protocol):\n"
            "    def next_token(self) -> str: ...\n"
            "class EmailSender(Protocol):\n"
            "    def send(self, to: str, token: str) -> None: ...\n"
            "class PasswordResetService:\n"
            "    def __init__(self, users: UserRepo, tokens: TokenGenerator, mailer: EmailSender) -> None:\n"
            "        self.users, self.tokens, self.mailer = users, tokens, mailer\n"
            "    def request_reset(self, email: str) -> bool:\n"
            "        if not email.strip() or not self.users.exists(email):\n"
            "            return False\n"
            "        self.mailer.send(email, self.tokens.next_token())\n"
            "        return True\n"
        ),
        "skips_send": (
            "from typing import Protocol\n"
            "class UserRepo(Protocol):\n"
            "    def exists(self, email: str) -> bool: ...\n"
            "class TokenGenerator(Protocol):\n"
            "    def next_token(self) -> str: ...\n"
            "class EmailSender(Protocol):\n"
            "    def send(self, to: str, token: str) -> None: ...\n"
            "class PasswordResetService:\n"
            "    def __init__(self, users: UserRepo, tokens: TokenGenerator, mailer: EmailSender) -> None:\n"
            "        self.users, self.tokens, self.mailer = users, tokens, mailer\n"
            "    def request_reset(self, email: str) -> bool:\n"
            "        normalized = email.strip().lower()\n"
            "        return bool(normalized and self.users.exists(normalized))\n"
        ),
    }

    for mutant_name, source in mutants.items():
        case_dir = tmp_path / mutant_name
        case_dir.mkdir()
        for filename in ("doubles.py", "test_reset_suite.py"):
            shutil.copy2(WORKSPACE_ROOT / filename, case_dir / filename)
        (case_dir / "notifier_service.py").write_text(source, encoding="utf-8")

        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-x", "test_reset_suite.py"],
            cwd=case_dir,
            env={**os.environ, "PYTHONPATH": str(case_dir)},
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert proc.returncode != 0, (
            f"test_reset_suite.py failed to catch regression '{mutant_name}'"
        )
