from __future__ import annotations

import inspect
from collections.abc import Callable

import pytest
import test_regression
from rag_reference import MultiTenantRagReference, create_reference_engine


def _collect_regression_tests() -> list[
    tuple[str, Callable[[Callable[[], MultiTenantRagReference]], None]]
]:
    tests = [
        (name, fn)
        for name, fn in inspect.getmembers(test_regression, inspect.isfunction)
        if name.startswith("test_")
    ]
    assert len(tests) >= 3, "Define at least 3 test_* regression functions in test_regression.py"
    return tests


def test_learner_regression_suite_passes_on_fixed_engine() -> None:
    tests = _collect_regression_tests()

    def fixed_factory() -> MultiTenantRagReference:
        return create_reference_engine(fault_mode=None)

    for name, fn in tests:
        try:
            fn(fixed_factory)
        except Exception as exc:  # pragma: no cover - surfaced when learner suite fails fixed engine
            pytest.fail(f"{name} unexpectedly failed against the fixed engine: {exc}")


def test_learner_regression_suite_catches_all_mutations() -> None:
    tests = _collect_regression_tests()

    for fault in ("cross_tenant_leak", "hallucinated_citation", "uncited_claim"):
        def buggy_factory(mode: str = fault) -> MultiTenantRagReference:
            return create_reference_engine(fault_mode=mode)  # type: ignore[arg-type]

        caught = False
        for _, fn in tests:
            try:
                fn(buggy_factory)
            except NotImplementedError:
                caught = False
                break
            except Exception:
                caught = True
                break
        assert caught, f"Your regression suite did NOT catch the '{fault}' mutation."
