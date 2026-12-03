from app import create_app
from fastapi.testclient import TestClient
from observability import REQUEST_ID_CTX, MetricsRegistry
from security import create_access_token


def test_jwt_401_vs_rbac_403_and_200() -> None:
    logs: list[dict[str, object]] = []
    registry = MetricsRegistry()
    client = TestClient(create_app(log_sink=logs, metrics=registry))

    assert client.get("/me").status_code == 401
    assert client.get("/me", headers={"Authorization": "Bearer invalid.jwt.tok"}).status_code == 401

    expired = create_access_token("u1", "viewer", ttl_seconds=-10)
    assert client.get("/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401

    viewer_tok = create_access_token("u-viewer", "viewer")
    admin_tok = create_access_token("u-admin", "admin")

    me = client.get(
        "/me",
        headers={"Authorization": f"Bearer {viewer_tok}", "X-Request-ID": "trace-me"},
    )
    assert me.status_code == 200
    assert me.json() == {"sub": "u-viewer", "role": "viewer", "request_id": "trace-me"}
    assert me.headers["X-Request-ID"] == "trace-me"

    denied = client.get("/admin/audit", headers={"Authorization": f"Bearer {viewer_tok}"})
    assert denied.status_code == 403

    allowed = client.get("/admin/audit", headers={"Authorization": f"Bearer {admin_tok}"})
    assert allowed.status_code == 200
    assert allowed.json()["audit"] == "ok"
    assert allowed.json()["actor"] == "u-admin"


def test_contextvars_isolation_structured_logs_and_metrics() -> None:
    logs: list[dict[str, object]] = []
    registry = MetricsRegistry()
    client = TestClient(create_app(log_sink=logs, metrics=registry))

    tok = create_access_token("u-1", "viewer")
    r_ok = client.get("/me", headers={"Authorization": f"Bearer {tok}", "X-Request-ID": "req-1"})
    assert r_ok.status_code == 200
    assert REQUEST_ID_CTX.get() is None

    r_boom = client.get("/boom", headers={"X-Request-ID": "req-boom"})
    assert r_boom.status_code == 500
    assert REQUEST_ID_CTX.get() is None

    r_fresh = client.get("/me", headers={"Authorization": f"Bearer {tok}"})
    assert r_fresh.status_code == 200
    assert r_fresh.headers["X-Request-ID"]
    assert r_fresh.headers["X-Request-ID"] != "req-boom"

    assert len(logs) == 3
    assert logs[0]["request_id"] == "req-1"
    assert logs[1]["request_id"] == "req-boom"
    assert logs[1]["status_code"] == 500

    snap = client.get("/metrics").json()
    assert snap["requests_total"] == 3
    assert snap["errors_total"] == 1
