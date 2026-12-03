from __future__ import annotations

import inspect
from collections.abc import Callable

import pytest
import test_regression
from app_reference import create_reference_app
from fastapi import FastAPI


def _collect_regression_tests() -> list[tuple[str, Callable[[Callable[[], FastAPI]], None]]]:
    tests = [
        (name, fn)
        for name, fn in inspect.getmembers(test_regression, inspect.isfunction)
        if name.startswith("test_")
    ]
    assert len(tests) >= 2, "Define at least 2 test_* regression functions in test_regression.py"
    return tests


def test_learner_regression_suite_passes_on_fixed_app() -> None:
    tests = _collect_regression_tests()

    def fixed_factory() -> FastAPI:
        return create_reference_app(fault_mode=None)

    for name, fn in tests:
        try:
            fn(fixed_factory)
        except Exception as exc:  # pragma: no cover - surfaced when learner suite fails fixed app
            pytest.fail(f"{name} unexpectedly failed against the fixed app: {exc}")


def test_learner_regression_suite_catches_context_leak_and_rfc9457_bugs() -> None:
    tests = _collect_regression_tests()

    for fault in ("context_leak", "rfc9457_leak"):
        def buggy_factory(mode: str = fault) -> FastAPI:
            return create_reference_app(fault_mode=mode)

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
        assert caught, (
            f"Your regression suite did NOT catch the '{fault}' production bug."
        )
