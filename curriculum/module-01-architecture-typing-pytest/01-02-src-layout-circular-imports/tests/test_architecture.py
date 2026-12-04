from __future__ import annotations

import ast
import os
import subprocess
import sys
from pathlib import Path

import domain
import ports
import pytest
from domain import ShipmentOrder
from ports import CarrierPort
from service import DispatchService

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


class FakeCarrier:
    def __init__(self) -> None:
        self.booked: list[ShipmentOrder] = []

    def book_shipment(self, order: ShipmentOrder) -> str:
        self.booked.append(order)
        return f"TRK-{order.order_id}"


def test_unidirectional_imports_and_dispatch() -> None:
    carrier = FakeCarrier()
    svc = DispatchService(carrier)
    order, tracking = svc.dispatch(" ORD-42 ", " Berlin ")
    assert order == ShipmentOrder("ORD-42", "Berlin", "DISPATCHED")
    assert tracking == "TRK-ORD-42"
    assert carrier.booked == [order]


def test_shipment_order_validation_and_batch_history() -> None:
    with pytest.raises(ValueError):
        ShipmentOrder("   ", "Berlin")
    with pytest.raises(ValueError):
        ShipmentOrder("ORD-1", "")

    carrier = FakeCarrier()
    svc = DispatchService(carrier)
    results = svc.dispatch_batch([("ORD-1", "Lisbon"), ("ORD-2", "Tokyo")])
    assert [r[1] for r in results] == ["TRK-ORD-1", "TRK-ORD-2"]
    assert svc.booked_history() == [("ORD-1", "TRK-ORD-1"), ("ORD-2", "TRK-ORD-2")]


def test_ports_exposes_carrier_protocol() -> None:
    assert hasattr(CarrierPort, "book_shipment")


def test_unidirectional_layer_boundaries_and_type_checking() -> None:
    assert domain.__file__ is not None
    domain_tree = ast.parse(
        Path(domain.__file__).read_text(encoding="utf-8"),
        filename=domain.__file__,
    )
    d_guarded, d_unguarded = _collect_module_imports(domain_tree.body, {"ports", "service"})
    assert d_guarded == [] and d_unguarded == [], (
        "domain.py must have zero imports from ports.py or service.py"
    )

    assert ports.__file__ is not None
    ports_tree = ast.parse(
        Path(ports.__file__).read_text(encoding="utf-8"),
        filename=ports.__file__,
    )
    p_svc_guarded, p_svc_unguarded = _collect_module_imports(ports_tree.body, {"service"})
    assert p_svc_guarded == [] and p_svc_unguarded == [], (
        "ports.py must never import service.py"
    )

    guarded, unguarded = _collect_module_imports(ports_tree.body, {"domain"})
    assert unguarded == [], "ports.py must not import domain at runtime"
    assert any(
        isinstance(stmt, ast.ImportFrom)
        and any(alias.name == "ShipmentOrder" for alias in stmt.names)
        for stmt in guarded
    ), "ports.py must import ShipmentOrder inside `if TYPE_CHECKING:`"

    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, ports; assert 'domain' not in sys.modules and 'service' not in sys.modules",
        ],
        cwd=WORKSPACE_ROOT,
        env={**os.environ, "PYTHONPATH": str(WORKSPACE_ROOT)},
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert proc.returncode == 0, (
        f"Importing ports.py pulled in domain/service at runtime: {proc.stderr}"
    )
