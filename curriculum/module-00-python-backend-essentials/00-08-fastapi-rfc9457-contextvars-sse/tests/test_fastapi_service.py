import asyncio

import httpx
from app import REQUEST_ID_CTX, create_app
from fastapi.testclient import TestClient


def test_layered_crud_rfc9457_and_request_id_context() -> None:
    app = create_app()
    client = TestClient(app)

    created = client.post(
        "/tickets",
        json={"id": "t-1", "title": "  Fix pool leak ", "priority": 2},
        headers={"X-Request-ID": "req-abc-123"},
    )
    assert created.status_code == 201
    assert created.headers["X-Request-ID"] == "req-abc-123"
    assert created.json() == {"id": "t-1", "title": "Fix pool leak", "priority": 2}
    assert REQUEST_ID_CTX.get() is None

    dup = client.post("/tickets", json={"id": "t-1", "title": "Dup"})
    assert dup.status_code == 409
    assert dup.headers["content-type"].startswith("application/problem+json")
    assert dup.json()["type"] == "urn:problem:conflict"
    assert dup.json()["status"] == 409

    missing = client.get("/tickets/does-not-exist")
    assert missing.status_code == 404
    assert missing.headers["content-type"].startswith("application/problem+json")
    assert missing.json()["type"] == "urn:problem:not-found"

    invalid = client.post("/tickets", json={"id": "   ", "title": "Bad", "priority": 99})
    assert invalid.status_code == 422
    assert invalid.headers["content-type"].startswith("application/problem+json")
    assert invalid.json()["type"] == "urn:problem:validation-error"


def test_sse_replay_via_last_event_id_and_context_propagation() -> None:
    async def _run() -> None:
        app = create_app()
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            await client.post(
                "/tickets",
                json={"id": "t-10", "title": "First"},
                headers={"X-Request-ID": "req-10"},
            )
            await client.post(
                "/tickets",
                json={"id": "t-11", "title": "Second"},
                headers={"X-Request-ID": "req-11"},
            )

            chunks: list[str] = []
            async with client.stream(
                "GET",
                "/tickets/events/stream?max_events=1",
                headers={"Last-Event-ID": "evt-1"},
            ) as resp:
                assert resp.status_code == 200
                assert resp.headers["content-type"].startswith("text/event-stream")
                async for text in resp.aiter_text():
                    chunks.append(text)

        body = "".join(chunks)
        assert "id: evt-2" in body
        assert "event: ticket.created" in body
        assert '"id": "t-11"' in body
        assert '"request_id": "req-11"' in body

    asyncio.run(_run())
