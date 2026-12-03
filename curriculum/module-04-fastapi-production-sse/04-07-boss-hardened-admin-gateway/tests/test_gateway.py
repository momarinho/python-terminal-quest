from __future__ import annotations

import asyncio

import httpx
from app import AuditEventBroker, create_app
from errors import REQUEST_ID_CTX
from fastapi.testclient import TestClient
from rate_limiter import SlidingWindowRateLimiter
from security import create_token


def test_gateway_auth_rbac_rfc9457_and_correlation() -> None:
    logs: list[dict[str, object]] = []
    client = TestClient(create_app(audit_sink=logs))

    assert client.get("/health").json() == {"status": "ok"}

    unauth = client.post(
        "/admin/policies",
        json={"policy_id": "p1", "rate_limit": 100},
        headers={"X-Request-ID": "trace-401"},
    )
    assert unauth.status_code == 401
    assert unauth.headers["content-type"].startswith("application/problem+json")
    assert unauth.headers["X-Request-ID"] == "trace-401"
    assert unauth.json()["request_id"] == "trace-401"

    auditor_tok = create_token("aud-1", "auditor")
    admin_tok = create_token("adm-1", "admin")

    forbidden = client.post(
        "/admin/policies",
        json={"policy_id": "p1", "rate_limit": 100},
        headers={"Authorization": f"Bearer {auditor_tok}"},
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["type"] == "urn:gateway:forbidden"

    created = client.post(
        "/admin/policies",
        json={"policy_id": "p1", "rate_limit": 100},
        headers={"Authorization": f"Bearer {admin_tok}", "X-Request-ID": "trace-201"},
    )
    assert created.status_code == 201
    assert created.json()["created_by"] == "adm-1"
    assert created.json()["request_id"] == "trace-201"

    fetched = client.get(
        "/admin/policies/p1",
        headers={"Authorization": f"Bearer {auditor_tok}"},
    )
    assert fetched.status_code == 200
    assert REQUEST_ID_CTX.get() is None
    assert len(logs) == 5


def test_gateway_conflict_not_found_validation_and_rate_limit() -> None:
    now = 100.0
    limiter = SlidingWindowRateLimiter(limit=2, window_seconds=5.0, clock=lambda: now)
    client = TestClient(create_app(rate_limiter=limiter))
    admin_tok = create_token("adm-1", "admin")
    headers = {"Authorization": f"Bearer {admin_tok}", "X-Client-ID": "cli-1"}

    assert client.post("/admin/policies", json={"policy_id": "p1", "rate_limit": 50}, headers=headers).status_code == 201
    assert client.post("/admin/policies", json={"policy_id": "p1", "rate_limit": 50}, headers=headers).status_code == 409

    limited = client.get("/admin/policies/p1", headers=headers)
    assert limited.status_code == 429
    assert limited.headers["content-type"].startswith("application/problem+json")
    assert limited.json()["type"] == "urn:gateway:rate-limited"
    assert int(limited.headers["Retry-After"]) >= 1

    now += 6.0
    assert client.get("/admin/policies/missing", headers=headers).status_code == 404

    invalid = client.post("/admin/policies", json={"policy_id": "x", "rate_limit": 0}, headers=headers)
    assert invalid.status_code == 422
    assert invalid.json()["type"] == "urn:gateway:validation-error"


def test_gateway_audit_sse_stream_with_rbac_and_cleanup() -> None:
    async def _run() -> None:
        broker = AuditEventBroker()
        app = create_app(audit_broker=broker, heartbeat_interval=0.02)
        admin_tok = create_token("adm-1", "admin")
        auditor_tok = create_token("aud-1", "auditor")
        transport = httpx.ASGITransport(app=app)

        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            unauth = await client.get("/admin/audit/stream")
            assert unauth.status_code == 401
            assert unauth.headers["content-type"].startswith("application/problem+json")

            async def _trigger_policy() -> None:
                await asyncio.sleep(0.05)
                res = await client.post(
                    "/admin/policies",
                    json={"policy_id": "p-sse", "rate_limit": 250},
                    headers={"Authorization": f"Bearer {admin_tok}", "X-Request-ID": "trace-sse"},
                )
                assert res.status_code == 201

            pub_task = asyncio.create_task(_trigger_policy())
            chunks: list[str] = []
            async with client.stream(
                "GET",
                "/admin/audit/stream?max_events=1",
                headers={"Authorization": f"Bearer {auditor_tok}"},
            ) as resp:
                assert resp.status_code == 200
                assert resp.headers["content-type"].startswith("text/event-stream")
                async for chunk in resp.aiter_text():
                    chunks.append(chunk)
            await pub_task

        stream_text = "".join(chunks)
        assert ": heartbeat\n\n" in stream_text
        assert "event: policy.created\n" in stream_text
        assert '"policy_id": "p-sse"' in stream_text
        assert '"request_id": "trace-sse"' in stream_text
        assert broker.active_subscribers == 0

    asyncio.run(_run())
