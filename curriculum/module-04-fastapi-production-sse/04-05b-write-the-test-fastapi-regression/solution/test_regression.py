from __future__ import annotations

from collections.abc import Callable

from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_request_id_does_not_leak_across_requests(app_factory: Callable[[], FastAPI]) -> None:
    """Reproduce stale contextvars leak after a failing request carrying X-Request-ID."""
    client = TestClient(app_factory(), raise_server_exceptions=False)

    err_res = client.get("/orders/crash", headers={"X-Request-ID": "req-leak-42"})
    assert err_res.status_code == 500

    ok_res = client.get("/orders/ok")
    assert ok_res.status_code == 200
    body = ok_res.json()
    assert ok_res.headers.get("X-Request-ID") != "req-leak-42"
    assert body.get("request_id") != "req-leak-42"
    assert bool(ok_res.headers.get("X-Request-ID"))


def test_rfc7807_problem_detail_and_no_secret_leak(app_factory: Callable[[], FastAPI]) -> None:
    """Verify HTTP 500 uses application/problem+json and hides internal secrets/DSNs."""
    client = TestClient(app_factory(), raise_server_exceptions=False)

    res = client.get("/orders/crash", headers={"X-Request-ID": "req-500"})
    assert res.status_code == 500
    assert res.headers.get("content-type", "").startswith("application/problem+json")

    payload = res.json()
    for key in ("type", "title", "status", "detail"):
        assert key in payload
    assert payload["status"] == 500
    assert "postgres://" not in res.text
    assert "supersecret" not in res.text
    assert "traceback" not in res.text.lower()
