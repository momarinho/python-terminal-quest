from __future__ import annotations

import ast
import os
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import config
import domain
import ports
import pytest
from config import BillingSettings
from domain import Receipt
from pydantic import ValidationError
from service import BillingOrchestrator

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]


def _is_type_checking_if(node: ast.AST) -> bool:
    if not isinstance(node, ast.If):
        return False
    test = node.test
    if isinstance(test, ast.Name):
        return test.id == "TYPE_CHECKING"
    if isinstance(test, ast.Attribute):
        return (
            isinstance(test.value, ast.Name)
            and test.value.id == "typing"
            and test.attr == "TYPE_CHECKING"
        )
    return False


def _collect_module_imports(
    statements: list[ast.stmt],
    targets: set[str],
    *,
    in_type_checking: bool = False,
) -> tuple[list[ast.stmt], list[ast.stmt]]:
    guarded: list[ast.stmt] = []
    unguarded: list[ast.stmt] = []
    for stmt in statements:
        if _is_type_checking_if(stmt):
            assert isinstance(stmt, ast.If)
            g, ug = _collect_module_imports(stmt.body, targets, in_type_checking=True)
            guarded.extend(g)
            unguarded.extend(ug)
            g_else, ug_else = _collect_module_imports(
                stmt.orelse, targets, in_type_checking=in_type_checking
            )
            guarded.extend(g_else)
            unguarded.extend(ug_else)
            continue

        target = guarded if in_type_checking else unguarded
        if (
            isinstance(stmt, ast.ImportFrom)
            and stmt.module is not None
            and stmt.module.split(".")[0] in targets
        ) or (
            isinstance(stmt, ast.Import)
            and any(alias.name.split(".")[0] in targets for alias in stmt.names)
        ):
            target.append(stmt)
        else:
            for child in ast.iter_child_nodes(stmt):
                if isinstance(child, ast.stmt):
                    g, ug = _collect_module_imports(
                        [child], targets, in_type_checking=in_type_checking
                    )
                    guarded.extend(g)
                    unguarded.extend(ug)
    return guarded, unguarded


class StubGateway:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Decimal, str]] = []

    def charge(self, account_id: str, total: Decimal, secret: str) -> str:
        self.calls.append((account_id, total, secret))
        return f"rcpt-{len(self.calls)}"


class FakeReceiptRepo:
    def __init__(self) -> None:
        self.items: dict[str, Receipt] = {}

    def save(self, receipt: Receipt) -> None:
        self.items[receipt.receipt_id] = receipt

    def get(self, receipt_id: str) -> Receipt | None:
        return self.items.get(receipt_id)


def test_billing_orchestrator_processes_subscription_and_usage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("BILLING_GATEWAY_SECRET", "sk_live_abc")
    monkeypatch.setenv("BILLING_TAX_RATE", "0.10")
    settings = BillingSettings()  # type: ignore[call-arg]
    gw = StubGateway()
    repo = FakeReceiptRepo()
    orch = BillingOrchestrator(settings, gw, repo)

    sub_out = orch.process({
        "kind": "subscription",
        "account_id": " acct-1 ",
        "plan_price": "25.00",
        "seats": 3,
    })
    assert sub_out == {
        "receipt_id": "rcpt-1",
        "account_id": "acct-1",
        "subtotal": "75.00",
        "tax": "7.50",
        "total": "82.50",
    }
    assert gw.calls == [("acct-1", Decimal("82.50"), "sk_live_abc")]
    assert repo.get("rcpt-1") is not None

    usage_out = orch.process({
        "kind": "usage",
        "account_id": " acct-2 ",
        "units": 4,
        "unit_price": "12.50",
    })
    assert usage_out == {
        "receipt_id": "rcpt-2",
        "account_id": "acct-2",
        "subtotal": "50.00",
        "tax": "5.00",
        "total": "55.00",
    }
    assert gw.calls[-1] == ("acct-2", Decimal("55.00"), "sk_live_abc")
    assert repo.get("rcpt-2") == Receipt(
        receipt_id="rcpt-2",
        account_id="acct-2",
        subtotal=Decimal("50.00"),
        tax=Decimal("5.00"),
        total=Decimal("55.00"),
    )


def test_billing_core_rejects_invalid_secret_or_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("BILLING_GATEWAY_SECRET", "   ")
    with pytest.raises(ValidationError):
        BillingSettings()  # type: ignore[call-arg]

    monkeypatch.setenv("BILLING_GATEWAY_SECRET", "sk_test")
    orch = BillingOrchestrator(BillingSettings(), StubGateway(), FakeReceiptRepo())  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        orch.process({"kind": "usage", "account_id": "a1", "units": 0, "unit_price": "1.00"})
    with pytest.raises(ValidationError):
        orch.process({"kind": "subscription", "account_id": "   ", "plan_price": "10.00", "seats": 1})


def test_billing_settings_tax_rate_boundaries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("BILLING_GATEWAY_SECRET", "sk_test")

    monkeypatch.delenv("BILLING_TAX_RATE", raising=False)
    assert BillingSettings().tax_rate == Decimal("0.10")  # type: ignore[call-arg]

    monkeypatch.setenv("BILLING_TAX_RATE", "0")
    assert BillingSettings().tax_rate == Decimal("0")  # type: ignore[call-arg]

    monkeypatch.setenv("BILLING_TAX_RATE", "0.99")
    assert BillingSettings().tax_rate == Decimal("0.99")  # type: ignore[call-arg]

    for bad_rate in ("-0.01", "1", "1.00"):
        monkeypatch.setenv("BILLING_TAX_RATE", bad_rate)
        with pytest.raises(ValidationError):
            BillingSettings()  # type: ignore[call-arg]


def test_unidirectional_import_boundaries_and_type_checking_isolation() -> None:
    assert config.__file__ is not None
    config_tree = ast.parse(
        Path(config.__file__).read_text(encoding="utf-8"),
        filename=config.__file__,
    )
    cfg_guarded, cfg_unguarded = _collect_module_imports(
        config_tree.body, {"domain", "ports", "service"}
    )
    assert cfg_guarded == [] and cfg_unguarded == [], (
        "config.py must not import domain, ports, or service"
    )

    assert domain.__file__ is not None
    domain_tree = ast.parse(
        Path(domain.__file__).read_text(encoding="utf-8"),
        filename=domain.__file__,
    )
    dom_guarded, dom_unguarded = _collect_module_imports(
        domain_tree.body, {"config", "ports", "service"}
    )
    assert dom_guarded == [] and dom_unguarded == [], (
        "domain.py must not import config, ports, or service"
    )

    assert ports.__file__ is not None
    ports_tree = ast.parse(
        Path(ports.__file__).read_text(encoding="utf-8"),
        filename=ports.__file__,
    )
    ports_forbidden_guarded, ports_forbidden_unguarded = _collect_module_imports(
        ports_tree.body, {"config", "service"}
    )
    assert ports_forbidden_guarded == [] and ports_forbidden_unguarded == [], (
        "ports.py must never import config or service"
    )

    guarded, unguarded = _collect_module_imports(ports_tree.body, {"domain"})
    assert unguarded == [], "ports.py must not import domain at runtime"
    assert any(
        isinstance(stmt, ast.ImportFrom)
        and any(alias.name == "Receipt" for alias in stmt.names)
        for stmt in guarded
    ), "ports.py must import Receipt inside `if TYPE_CHECKING:`"

    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, ports; assert not ({'domain', 'config', 'service'} & sys.modules.keys())",
        ],
        cwd=WORKSPACE_ROOT,
        env={**os.environ, "PYTHONPATH": str(WORKSPACE_ROOT)},
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert proc.returncode == 0, (
        f"Importing ports.py loaded local layers at runtime: {proc.stderr}"
    )
