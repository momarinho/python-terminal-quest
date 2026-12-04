from __future__ import annotations

import asyncio
import contextlib
import json

import httpx
from app import create_app
from sse import EventBroker, EventItem, format_sse_event, format_sse_heartbeat, stream_events


def test_sse_framing_helpers() -> None:
    frame = format_sse_event(
        EventItem(id="evt-9", event="order.paid", data={"order_id": "ord-9", "cents": 4200})
    )
    assert frame.endswith("\n\n")
    lines = frame.strip().splitlines()
    assert lines[0] == "id: evt-9"
    assert lines[1] == "event: order.paid"
    assert lines[2].startswith("data: ")
    assert json.loads(lines[2].removeprefix("data: ")) == {"order_id": "ord-9", "cents": 4200}

    hb = format_sse_heartbeat("keepalive")
    assert hb == ": keepalive\n\n"


def test_sse_endpoint_streams_events_and_heartbeats() -> None:
    async def _run() -> None:
        broker = EventBroker()
        disconnects = 0

        def _on_disconnect() -> None:
            nonlocal disconnects
            disconnects += 1

        app = create_app(broker, heartbeat_interval=0.02, on_disconnect=_on_disconnect)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            async def _publisher() -> None:
                await asyncio.sleep(0.05)
                await client.post("/events", json={"event": "job.started", "data": {"job": 1}})
                await client.post("/events", json={"event": "job.done", "data": {"job": 1}})

            pub_task = asyncio.create_task(_publisher())
            chunks: list[str] = []
            async with client.stream("GET", "/events/stream?max_events=2") as resp:
                assert resp.status_code == 200
                assert resp.headers["content-type"].startswith("text/event-stream")
                assert resp.headers["cache-control"] == "no-cache"
                async for text in resp.aiter_text():
                    chunks.append(text)
            await pub_task

        full_stream = "".join(chunks)
        assert ": heartbeat\n\n" in full_stream
        assert "event: job.started\n" in full_stream
        assert "event: job.done\n" in full_stream
        assert broker.active_subscribers == 0
        assert disconnects == 1

    asyncio.run(_run())


def test_sse_clean_disconnect_and_cancellation_cleanup() -> None:
    class _FakeRequest:
        def __init__(self, disconnect_after: int | None = None) -> None:
            self._checks = 0
            self._disconnect_after = disconnect_after

        async def is_disconnected(self) -> bool:
            self._checks += 1
            return self._disconnect_after is not None and self._checks > self._disconnect_after

    async def _run() -> None:
        broker = EventBroker()
        disconnects = 0

        def _mark() -> None:
            nonlocal disconnects
            disconnects += 1

        # 1. Disconnect detected via request.is_disconnected()
        req1 = _FakeRequest(disconnect_after=1)
        gen1 = stream_events(req1, broker, heartbeat_interval=0.01, on_disconnect=_mark)  # type: ignore[arg-type]
        items1 = [chunk async for chunk in gen1]
        assert items1 == [": heartbeat\n\n"]
        assert broker.active_subscribers == 0
        assert disconnects == 1

        # 2. Task cancellation while awaiting queue.get()
        req2 = _FakeRequest(disconnect_after=None)
        gen2 = stream_events(req2, broker, heartbeat_interval=10.0, on_disconnect=_mark)  # type: ignore[arg-type]

        async def _consume() -> None:
            async for _ in gen2:
                pass

        task = asyncio.create_task(_consume())
        await asyncio.sleep(0.02)
        assert broker.active_subscribers == 1
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        assert broker.active_subscribers == 0
        assert disconnects == 2

    asyncio.run(_run())


def test_sse_bounded_queue_backpressure_drops_oldest() -> None:
    async def _run() -> None:
        broker = EventBroker(max_queue_size=2, history_size=10)
        queue = broker.subscribe()
        assert queue.maxsize == 2

        broker.publish("job.step", {"step": 1})
        broker.publish("job.step", {"step": 2})
        broker.publish("job.step", {"step": 3})

        assert queue.qsize() == 2
        kept = [queue.get_nowait(), queue.get_nowait()]
        assert [item.id for item in kept] == ["evt-2", "evt-3"]
        broker.unsubscribe(queue)

    asyncio.run(_run())


def test_sse_last_event_id_replay_and_unknown_id() -> None:
    async def _run() -> None:
        broker = EventBroker(max_queue_size=4, history_size=10)
        app = create_app(broker, heartbeat_interval=0.02)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            r1 = await client.post("/events", json={"event": "job.step", "data": {"step": 1}})
            r2 = await client.post("/events", json={"event": "job.step", "data": {"step": 2}})
            r3 = await client.post("/events", json={"event": "job.step", "data": {"step": 3}})
            assert r1.status_code == 201 and r2.status_code == 201 and r3.status_code == 201

            chunks: list[str] = []
            async with client.stream(
                "GET",
                "/events/stream?max_events=2",
                headers={"Last-Event-ID": "evt-1"},
            ) as resp:
                assert resp.status_code == 200
                async for text in resp.aiter_text():
                    chunks.append(text)

        replayed = "".join(chunks)
        assert "id: evt-1\n" not in replayed
        assert "id: evt-2\n" in replayed
        assert "id: evt-3\n" in replayed
        assert broker.active_subscribers == 0

        unknown_queue = broker.subscribe(last_event_id="evt-missing")
        assert unknown_queue.empty()
        broker.unsubscribe(unknown_queue)

    asyncio.run(_run())
