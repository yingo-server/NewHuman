"""P3 tests: async turn queue, worker claim/failure, SSE resume & auth."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import pytest
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.adapters.channel.outbox import OutboxChannelAdapter
from app.adapters.db.turn_repositories import (
    SQLOutboxRepository,
    SQLTurnRepository,
)
from app.core.config import Settings
from app.core.db import Base
from app.main import create_app
from app.worker import WorkerLoop


class FakeLLM:
    def __init__(self, text: str = "reply", fail: bool = False) -> None:
        self.text = text
        self.fail = fail
        self.calls = 0

    async def generate(self, system: str, user: str) -> Any:
        self.calls += 1
        if self.fail:
            raise RuntimeError("boom")
        return type(
            "R",
            (),
            {"text": self.text, "model": "fake", "usage": {"input_tokens": 1, "output_tokens": 1}},
        )()


def _settings() -> Settings:
    return Settings(
        database_url="sqlite+aiosqlite:///:memory:",
        admin_password="test-pass",
        fernet_key=Fernet.generate_key().decode(),
        token_ttl=3600,
        worker_enabled=False,  # tests drive the worker explicitly
        worker_interval=0.5,
    )


@pytest.fixture
async def api_client() -> AsyncIterator[tuple[AsyncClient, Any, async_sessionmaker[Any]]]:
    app = create_app()
    app.state.settings = _settings()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    async with app.router.lifespan_context(app):
        app.state.db.engine = engine
        app.state.db.sessionmaker = factory
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client, app, factory
    await engine.dispose()


def _worker(app: Any, factory: async_sessionmaker[Any], llm: FakeLLM) -> WorkerLoop:
    return WorkerLoop(
        app.state.settings,
        factory,
        lambda: llm,
        lambda sid, tid, session: OutboxChannelAdapter(SQLOutboxRepository(session), sid, tid),
    )


async def _token(client: AsyncClient) -> str:
    response = await client.post("/api/v1/auth/login", json={"password": "test-pass"})
    assert response.status_code == 200
    return response.json()["token"]


def _sse_events(text: str) -> list[dict[str, Any]]:
    import json

    events: list[dict[str, Any]] = []
    for chunk in text.split("\n\n"):
        line = chunk.strip()
        if line.startswith("data: "):
            events.append(json.loads(line[6:]))
    return events


async def test_async_returns_202_queued(api_client: tuple[AsyncClient, Any, Any]) -> None:
    client, app, factory = api_client
    token = await _token(client)
    llm = FakeLLM()
    response = await client.post(
        "/api/v1/sessions/s1/turns",
        json={"text": "hello", "async": True},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 202
    body = response.json()
    assert body["state"] == "queued"
    assert body["turn_id"]
    assert llm.calls == 0  # async=true must not call the LLM
    turn = await client.get(
        f"/api/v1/turns/{body['turn_id']}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert turn.json()["state"] == "queued"
    events = await client.get(
        f"/api/v1/turns/{body['turn_id']}/events",
        headers={"Authorization": f"Bearer {token}"},
    )
    items = events.json()["items"]
    assert [e["type"] for e in items] == ["turn.queued"]
    payload = items[0]["payload"]
    assert payload["text"] == "hello" and payload["source"] == "web" and payload["mode"] == "chat"
    assert payload.get("trace_id")  # I9 event trace


async def test_worker_processes_queued_turn(api_client: tuple[AsyncClient, Any, Any]) -> None:
    client, app, factory = api_client
    token = await _token(client)
    llm = FakeLLM("done")
    created = await client.post(
        "/api/v1/sessions/s1/turns",
        json={"text": "hello", "async": True},
        headers={"Authorization": f"Bearer {token}"},
    )
    tid = created.json()["turn_id"]
    worker = _worker(app, factory, llm)
    assert await worker.run_once() == 1
    assert worker.processed == 1
    assert llm.calls == 1
    turn = await client.get(f"/api/v1/turns/{tid}", headers={"Authorization": f"Bearer {token}"})
    assert turn.json()["state"] in {"delivered", "partial", "failed", "refused", "draft"}
    events = await client.get(
        f"/api/v1/turns/{tid}/events", headers={"Authorization": f"Bearer {token}"}
    )
    types = [e["type"] for e in events.json()["items"]]
    assert types.count("turn.queued") == 1  # no duplicate enqueue event
    assert "turn.completed" in types
    assert "gate.decided" in types
    assert "turn.completed" in types


async def test_worker_marks_failed_on_error(api_client: tuple[AsyncClient, Any, Any]) -> None:
    client, app, factory = api_client
    token = await _token(client)
    worker = _worker(app, factory, FakeLLM(fail=True))
    created = await client.post(
        "/api/v1/sessions/s1/turns",
        json={"text": "hello", "async": True},
        headers={"Authorization": f"Bearer {token}"},
    )
    tid = created.json()["turn_id"]
    assert await worker.run_once() == 1
    assert worker.failed == 1
    turn = await client.get(f"/api/v1/turns/{tid}", headers={"Authorization": f"Bearer {token}"})
    assert turn.json()["state"] == "failed"
    events = await client.get(
        f"/api/v1/turns/{tid}/events", headers={"Authorization": f"Bearer {token}"}
    )
    items = events.json()["items"]
    assert any(
        e["type"] == "turn.state_changed" and e["payload"].get("to") == "failed" for e in items
    )
    assert items[-1]["type"] == "turn.completed"
    # Worker loop itself is still usable after a failure.
    assert await worker.run_once() == 0


async def test_worker_claim_is_exclusive(api_client: tuple[AsyncClient, Any, Any]) -> None:
    client, app, factory = api_client
    token = await _token(client)
    created = await client.post(
        "/api/v1/sessions/s1/turns",
        json={"text": "hello", "async": True},
        headers={"Authorization": f"Bearer {token}"},
    )
    tid = created.json()["turn_id"]
    # Two concurrent workers: only one can claim the single queued turn.
    workers = [_worker(app, factory, FakeLLM()) for _ in range(2)]
    results = await asyncio.gather(*(w._claim() for w in workers))
    claimed = [turn.id for turn in results if turn is not None]
    assert claimed == [tid]
    # A further claim finds nothing.
    assert await workers[0]._claim() is None
    # cleanup: mark the claimed turn terminal so the test DB is consistent
    async with factory() as session:
        repo = SQLTurnRepository(session)
        await repo.update(tid, {"state": "failed"})
        await session.commit()


async def test_sse_ordered_events_and_end(api_client: tuple[AsyncClient, Any, Any]) -> None:
    client, app, factory = api_client
    token = await _token(client)
    worker = _worker(app, factory, FakeLLM("ok"))
    created = await client.post(
        "/api/v1/sessions/s1/turns",
        json={"text": "hello", "async": True},
        headers={"Authorization": f"Bearer {token}"},
    )
    tid = created.json()["turn_id"]
    # Start SSE while the turn is still queued; process it concurrently.
    stream_task = asyncio.create_task(
        client.get(f"/api/v1/turns/{tid}/stream", headers={"Authorization": f"Bearer {token}"})
    )
    await asyncio.sleep(0.05)
    await worker.run_once()
    response = await asyncio.wait_for(stream_task, timeout=15)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = _sse_events(response.text)
    seqs = [e["seq"] for e in events]
    assert seqs == sorted(seqs)
    assert seqs == list(range(1, len(events) + 1))
    types = [e["type"] for e in events]
    assert types[0] == "turn.queued"
    assert types[-1] == "turn.completed"


async def test_sse_resume_after_seq(api_client: tuple[AsyncClient, Any, Any]) -> None:
    client, app, factory = api_client
    token = await _token(client)
    worker = _worker(app, factory, FakeLLM("ok"))
    created = await client.post(
        "/api/v1/sessions/s1/turns",
        json={"text": "hello", "async": True},
        headers={"Authorization": f"Bearer {token}"},
    )
    tid = created.json()["turn_id"]
    await worker.run_once()
    response = await asyncio.wait_for(
        client.get(
            f"/api/v1/turns/{tid}/stream?after_seq=2", headers={"Authorization": f"Bearer {token}"}
        ),
        timeout=15,
    )
    events = _sse_events(response.text)
    assert events
    assert events[0]["seq"] >= 3
    assert all(e["seq"] > 2 for e in events)


async def test_sse_token_query_auth(api_client: tuple[AsyncClient, Any, Any]) -> None:
    client, app, factory = api_client
    token = await _token(client)
    worker = _worker(app, factory, FakeLLM("ok"))
    created = await client.post(
        "/api/v1/sessions/s1/turns",
        json={"text": "hello", "async": True},
        headers={"Authorization": f"Bearer {token}"},
    )
    tid = created.json()["turn_id"]
    await worker.run_once()

    # Header bearer works.
    headered = await asyncio.wait_for(
        client.get(f"/api/v1/turns/{tid}/stream", headers={"Authorization": f"Bearer {token}"}),
        timeout=15,
    )
    assert headered.status_code == 200

    # A query-string token is no longer accepted (it would leak into logs).
    query = await client.get(f"/api/v1/turns/{tid}/stream?token={token}")
    assert query.status_code == 401

    # Missing / invalid tokens are rejected before streaming.
    missing = await client.get(f"/api/v1/turns/{tid}/stream")
    assert missing.status_code == 401
    bad = await client.get(
        f"/api/v1/turns/{tid}/stream", headers={"Authorization": "Bearer invalid"}
    )
    assert bad.status_code == 401


async def test_sse_missing_turn_404(api_client: tuple[AsyncClient, Any, Any]) -> None:
    client, app, factory = api_client
    token = await _token(client)
    response = await client.get(
        "/api/v1/turns/nope/stream", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 404
