from __future__ import annotations

from collections.abc import Callable

from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_request_id_does_not_leak_across_requests(app_factory: Callable[[], FastAPI]) -> None:
    """Reproduce stale contextvars leak after a failing request carrying X-Request-ID."""
    client = TestClient(app_factory(), raise_server_exceptions=False)
    _ = client
    raise NotImplementedError("Write regression assertions for request ID isolation")


def test_rfc7807_problem_detail_and_no_secret_leak(app_factory: Callable[[], FastAPI]) -> None:
    """Verify HTTP 500 uses application/problem+json and hides internal secrets/DSNs."""
    client = TestClient(app_factory(), raise_server_exceptions=False)
    _ = client
    raise NotImplementedError("Write regression assertions for RFC 7807 problem+json")
