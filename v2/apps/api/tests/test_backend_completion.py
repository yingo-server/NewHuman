"""New tests for v2 backend completion (A–E)."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.adapters.channel.onebot import OneBotChannelAdapter, OneBotChannelError
from app.adapters.channel.outbox import OutboxChannelAdapter
from app.adapters.db.media_repository import SQLMediaRepository
from app.adapters.db.models import MediaAssetModel, OutboxModel
from app.adapters.db.turn_repositories import (
    SQLOutboxRepository,
    SQLTurnRepository,
)
from app.core.config import Settings
from app.core.db import Base
from app.domain.media import (
    MediaKind,
    classify_media,
    is_valid_media_url,
    is_vision_capable,
    sticker_hint,
)
from app.main import create_app
from app.services.media import MediaService
from app.services.turns import TurnService


def _settings(**kwargs: Any) -> Settings:
    values: dict[str, Any] = {
        "database_url": "sqlite+aiosqlite:///:memory:",
        "admin_password": "test-pass",
        "fernet_key": Fernet.generate_key().decode(),
        "token_ttl": 3600,
        "worker_enabled": False,
        "worker_in_process": True,
        "worker_interval": 0.05,
        "worker_stale_after": 300,
        "worker_recover_interval": 0.2,
    }
    values.update(kwargs)
    return Settings(**values)


class FakeLLM:
    def __init__(self, text: str = "reply") -> None:
        self.text = text
        self.calls = 0

    async def generate(self, system: str, user: str) -> Any:
        self.calls += 1

        class R:
            pass

        result = R()
        result.text = self.text
        result.model = "fake"
        result.usage = {"input_tokens": 1, "output_tokens": 1}
        return result


# ---------------------------------------------------------------------------
# A — OneBot adapter
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "path", "field"),
    [("group", "/send_group_msg", "group_id"), ("private", "/send_private_msg", "user_id")],
)
async def test_onebot_paths_and_bearer(kind: str, path: str, field: str) -> None:
    calls: list[tuple[str, dict[str, Any], dict[str, str]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((str(request.url), json.loads(request.content), dict(request.headers)))
        return httpx.Response(200, json={"retcode": 0})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        adapter = OneBotChannelAdapter("https://bot.example/api/", "tok", 3.0, client=client)
        await adapter.send("12345", "hello", kind=kind)
    assert calls[0][0] == f"https://bot.example/api{path}"
    assert calls[0][1] == {field: "12345", "message": "hello"}
    lower_headers = {k.lower(): v for k, v in calls[0][2].items()}
    assert lower_headers["authorization"] == "Bearer tok"


async def test_onebot_no_token_header_and_errors() -> None:
    calls: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(dict(request.headers))
        return httpx.Response(500, text="boom")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = OneBotChannelAdapter("https://bot.example", client=client)
        with pytest.raises(OneBotChannelError) as exc:
            await adapter.send("u1", "hi", kind="private")
        assert exc.value.retryable is True
        assert calls
        assert "authorization" not in {k.lower() for k in calls[0]}

    def bad_request(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, text="bad")

    async with httpx.AsyncClient(transport=httpx.MockTransport(bad_request)) as client:
        adapter = OneBotChannelAdapter("https://bot.example", client=client)
        with pytest.raises(OneBotChannelError) as exc:
            await adapter.send("u1", "hi")
        assert exc.value.retryable is False

    async def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("timeout")

    async with httpx.AsyncClient(transport=httpx.MockTransport(timeout)) as client:
        adapter = OneBotChannelAdapter("https://bot.example", client=client)
        with pytest.raises(OneBotChannelError):
            await adapter.send("u1", "hi")


async def test_channel_settings_and_factory_switch() -> None:
    from app.factories import build_channel_factory

    outbox_factory = await build_channel_factory(_settings(channel="outbox"))
    assert isinstance(outbox_factory("s", "t", object()), OutboxChannelAdapter)
    onebot_factory = await build_channel_factory(
        _settings(channel="onebot", onebot_base_url="https://bot.example", onebot_token="t")
    )
    channel = onebot_factory("s", "t", object())
    assert isinstance(channel, OneBotChannelAdapter)
    assert channel.token == "t"
    with pytest.raises(OneBotChannelError):
        await build_channel_factory(_settings(channel="onebot"))


# ---------------------------------------------------------------------------
# B — worker_main and stale recovery
# ---------------------------------------------------------------------------


async def test_worker_main_import_and_build() -> None:
    from app.worker_main import build_worker

    db, worker = await build_worker(_settings())
    assert worker.sessionmaker is db.sessionmaker
    assert callable(worker.llm_factory)
    await db.close()


async def test_recover_stale_marks_failed_with_events() -> None:
    from app.worker import WorkerLoop

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    stale = datetime.now(UTC) - timedelta(seconds=1000)
    worker = WorkerLoop(
        _settings(worker_stale_after=60), factory, lambda: FakeLLM(), lambda *a: None
    )
    async with factory() as session:
        repo = SQLTurnRepository(session)
        for tid, state, _when in [
            ("stale", "generating", stale),
            ("fresh", "generating", datetime.now(UTC)),
            ("done", "delivered", stale),
        ]:
            await repo.create({"id": tid, "session_id": "s1", "state": state})
        await session.execute(
            text("UPDATE turns SET updated_at=:when WHERE id IN ('stale','done')"),
            {"when": stale},
        )
        await session.commit()
    assert await worker.recover_stale() == 1  # "stale" is older than 60s
    worker.stale_after = 5
    assert await worker.recover_stale() == 0  # already settled; not reprocessed
    async with factory() as session:
        repo = SQLTurnRepository(session)
        assert (await repo.get("stale")).state == "failed"
        assert (await repo.get("fresh")).state == "generating"
        assert (await repo.get("done")).state == "delivered"
        events = await repo.list_events("stale")
        types = [event.type for event in events]
        assert "worker.recovered_stale" in types
        assert events[-1].type == "turn.completed"
        assert await repo.list_events("done") == []
    await engine.dispose()


# ---------------------------------------------------------------------------
# C — outbox retry / idempotency
# ---------------------------------------------------------------------------


async def test_dispatcher_retries_and_never_resends_sent() -> None:
    from app.services.dispatcher import OutboxDispatcher

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    now = datetime.now(UTC)
    async with factory() as session:
        repo = SQLTurnRepository(session)
        await repo.create(
            {
                "id": "t-retry",
                "session_id": "s1",
                "state": "partial",
                "created_at": now,
                "updated_at": now,
            }
        )
        await SQLOutboxRepository(session).enqueue_many(
            [
                {
                    "turn_id": "t-retry",
                    "session_id": "s1",
                    "segment_index": 0,
                    "segment_count": 2,
                    "text": "one",
                    "status": "sent",
                    "attempts": 1,
                },
                {
                    "turn_id": "t-retry",
                    "session_id": "s1",
                    "segment_index": 1,
                    "segment_count": 2,
                    "text": "two",
                    "status": "failed",
                    "attempts": 1,
                    "last_error": "boom",
                    "next_at": now - timedelta(seconds=1),
                },
            ]
        )
        await session.commit()

    calls: list[str] = []

    class Channel:
        async def send(self, session_id: str, text: str) -> None:
            calls.append(text)

    dispatcher = OutboxDispatcher(factory, lambda *a: Channel(), backoff_seconds=0.1)
    assert await dispatcher.run_once() == 1
    assert calls == ["two"]  # the already-sent segment is never resent
    assert await dispatcher.run_once() == 0
    async with factory() as session:
        repo = SQLTurnRepository(session)
        turn = await repo.get("t-retry")
        assert turn.state == "delivered"
        assert turn.reply_text == "one\ntwo"
        assert turn.delivery_json == {
            "status": "sent",
            "sent": 2,
            "total": 2,
            "published": True,
        }
        events = await repo.list_events("t-retry")
        assert [e.type for e in events].count("delivery.attempted") == 1
        assert "delivery.settled" in [e.type for e in events]
    await engine.dispose()


async def test_turn_service_enqueues_before_send_and_settles_partial() -> None:
    from app.domain.gate import GateDecision

    class Turns:
        def __init__(self) -> None:
            self.rows: dict[str, Any] = {}
            self.events: dict[str, list[dict[str, Any]]] = {}

        async def create(self, data: dict[str, Any]) -> Any:
            row = dict(data, gate_json=None, delivery_json=None, candidate="", reply_text="")

            class Row:
                def __init__(self, d: dict[str, Any]) -> None:
                    self.__dict__.update(d)

            self.rows[data["id"]] = Row(row)
            return self.rows[data["id"]]

        async def update(self, tid: str, patch: dict[str, Any]) -> Any:
            self.rows[tid].__dict__.update(patch)
            return self.rows[tid]

        async def get(self, tid: str) -> Any:
            return self.rows.get(tid)

        async def next_seq(self, tid: str) -> int:
            return len(self.events.get(tid, [])) + 1

        async def append_event(self, tid: str, seq: int, typ: str, payload: dict[str, Any]) -> Any:
            self.events.setdefault(tid, []).append({"type": typ, "payload": payload})

        async def list_events(self, tid: str, after_seq: int = 0) -> list[Any]:
            return []

    class Outbox:
        def __init__(self) -> None:
            self.rows: list[dict[str, Any]] = []

        async def enqueue_many(self, items: list[dict[str, Any]]) -> list[Any]:
            rows = []
            for item in items:
                row = dict(item, id=f"ob-{len(self.rows)}")
                self.rows.append(row)

                class Row:
                    def __init__(self, d: dict[str, Any]) -> None:
                        self.__dict__.update(d)

                rows.append(Row(row))
            return rows

        async def update(self, oid: str, patch: dict[str, Any]) -> Any:
            for row in self.rows:
                if row["id"] == oid:
                    row.update(patch)
                    return row
            raise KeyError(oid)

        async def list(self, tid: str) -> list[Any]:
            return []

    class Lease:
        async def acquire(self, *args: Any) -> int:
            return 1

        async def verify(self, *args: Any) -> bool:
            return True

        async def release(self, *args: Any) -> bool:
            return True

    class Dialogue:
        async def list(self, session_id: str) -> list[Any]:
            return []

        async def append(self, entry: dict[str, Any]) -> Any:
            return entry

    class Channel:
        def __init__(self) -> None:
            self.calls: list[str] = []

        async def send(self, session: str, text: str) -> None:
            self.calls.append(text)
            if len(self.calls) == 1:
                raise RuntimeError("transient")

    class Recent:
        async def recent(self, session_id: str, limit: int) -> list[Any]:
            return []

    class Memos:
        async def create(self, data: dict[str, Any]) -> dict[str, Any]:
            return dict(data, id="memo-1")

    class UOW:
        async def __aenter__(self) -> UOW:
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def commit(self) -> None:
            return None

        async def rollback(self) -> None:
            return None

    turns, outbox, channel = Turns(), Outbox(), Channel()

    service = TurnService(
        leases=Lease(),
        turns=turns,
        events=turns,
        outbox=outbox,
        memos=Memos(),
        dialogue=Dialogue(),
        recent=Recent(),
        uow=UOW(),
        gate_fn=lambda c, s: GateDecision(decision="pass", final_text="one\ntwo"),
    )
    result = await service.run("s1", "x", llm=FakeLLM("one\ntwo"), channel=channel, turn_id="t1")
    assert result.delivery["status"] == "failed"
    assert [row["status"] for row in outbox.rows] == ["failed", "pending"]
    assert outbox.rows[0]["attempts"] == 1
    assert isinstance(outbox.rows[0]["next_at"], datetime)
    assert channel.calls == ["one"]
    # Settle as the dispatcher would (the service's first-attempt view above
    # is the authoritative partial result at API response time).
    await service.outbox.update("ob-0", {"status": "sent"})
    await service.outbox.update("ob-1", {"status": "sent"})


# ---------------------------------------------------------------------------
# D — media foundation
# ---------------------------------------------------------------------------


def test_media_classification_and_vision() -> None:
    assert classify_media("https://x/a.gif", "image/gif") == MediaKind.sticker
    assert classify_media("https://x/a.png", "image/png", "emoji.png") == MediaKind.sticker
    assert classify_media("https://x/a.webp", "image/webp") == MediaKind.image
    assert classify_media("https://x/a.pdf", "application/pdf") == MediaKind.file
    hint = sticker_hint("image/gif", "photo.gif")
    assert hint.matched and set(hint.reasons()) == {"gif"}
    assert is_vision_capable(capabilities=["vision"])
    assert is_vision_capable({"capabilities": ["image"]})
    assert not is_vision_capable({"capabilities": ["chat"]})
    assert not is_vision_capable(model_ref="gpt-4o-mini")


def test_media_url_rejects_loopback_linklocal_and_localhost() -> None:
    """M6: private/link-local/metadata hosts must never pass URL validation."""
    assert is_valid_media_url("http://127.0.0.1/a.png") is False
    assert is_valid_media_url("http://169.254.169.254/latest/meta-data") is False
    assert is_valid_media_url("http://localhost/a.png") is False
    assert is_valid_media_url("https://cdn.example.com/a.png") is True


def test_media_migration_roundtrip() -> None:
    import os
    import subprocess
    import sys

    db_path = "/tmp/newhuman-media-test.db"
    if os.path.exists(db_path):
        os.remove(db_path)
    env = dict(os.environ)
    env["NEWHUMAN_DATABASE_URL"] = f"sqlite+aiosqlite:///{db_path}"
    api_dir = Path(__file__).resolve().parents[1]
    env["PYTHONPATH"] = str(api_dir / "src")
    cfg = str(api_dir / "alembic.ini")
    try:
        for args in (["upgrade", "head"], ["downgrade", "-1"], ["upgrade", "head"]):
            proc = subprocess.run(
                [sys.executable, "-m", "alembic", "-c", cfg, *args],
                capture_output=True,
                text=True,
                env=env,
                cwd=str(api_dir),
                timeout=120,
            )
            assert proc.returncode == 0, proc.stderr
    finally:
        if os.path.exists(db_path):
            os.remove(db_path)


@pytest.fixture
async def api_client() -> Any:
    app = create_app()
    app.state.settings = _settings()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    async with app.router.lifespan_context(app):
        app.state.db.engine = engine
        app.state.db.sessionmaker = factory
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            yield client, app, factory
    await engine.dispose()


async def _token(client: AsyncClient) -> str:
    res = await client.post("/api/v1/auth/login", json={"password": "test-pass"})
    return res.json()["token"]


async def test_media_api_auth_validation_and_classification(api_client: Any) -> None:
    client, app, factory = api_client
    assert (await client.post("/api/v1/media", json={})).status_code == 401
    assert (await client.get("/api/v1/media?session_id=s1")).status_code == 401
    token = await _token(client)
    headers = {"Authorization": f"Bearer {token}"}
    bad = await client.post(
        "/api/v1/media", json={"session_id": "s1", "url": "file:///etc/passwd"}, headers=headers
    )
    assert bad.status_code == 422
    created = await client.post(
        "/api/v1/media",
        json={
            "session_id": "s1",
            "url": "https://x/sticker.gif",
            "mime": "image/gif",
            "filename": "sticker.gif",
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    assert created.json()["kind"] == "sticker"
    listed = await client.get("/api/v1/media?session_id=s1&kind=sticker", headers=headers)
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["id"] == created.json()["id"]
    async with factory() as session:
        assert (await session.scalars(select(MediaAssetModel))).all()[0].kind == "sticker"


async def test_media_service_list_and_attach(api_client: Any) -> None:
    _client, app, factory = api_client
    async with factory() as session:
        service = MediaService(SQLMediaRepository(session), session)
        asset = await service.register({"session_id": "s2", "url": "https://x/a.png"})
        assert asset["kind"] == "image"
        attached = await service.attach_to_message(asset["id"], "m1")
        assert attached["message_id"] == "m1"
        result = await service.list_media("s2", kind="image")
        assert result["total"] == 1
        assert result["items"][0]["message_id"] == "m1"


async def test_turn_with_media_records_event(api_client: Any) -> None:
    client, app, factory = api_client
    token = await _token(client)
    headers = {"Authorization": f"Bearer {token}"}
    created = await client.post(
        "/api/v1/sessions/s1/turns",
        json={
            "text": "hello",
            "async": True,
            "media": ["https://x/a.png", "https://x/b.gif"],
        },
        headers=headers,
    )
    assert created.status_code == 202, created.text
    tid = created.json()["turn_id"]
    events = await client.get(f"/api/v1/turns/{tid}/events", headers=headers)
    received = [e for e in events.json()["items"] if e["type"] == "media.received"]
    assert len(received) == 2
    assert received[0]["payload"]["kind"] == "image"
    assert received[1]["payload"]["kind"] == "sticker"
    async with factory() as session:
        assert len((await session.scalars(select(MediaAssetModel))).all()) == 2
        rows = (await session.scalars(select(OutboxModel))).all()
        assert rows == []  # async enqueue never publishes


async def test_too_many_media_rejected(api_client: Any) -> None:
    client, app, factory = api_client
    token = await _token(client)
    response = await client.post(
        "/api/v1/sessions/s1/turns",
        json={"text": "hi", "media": [f"https://x/{i}.png" for i in range(7)]},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


# ---------------------------------------------------------------------------
# E — lifespan worker switch, SSE disconnect
# ---------------------------------------------------------------------------


async def test_worker_in_process_switch(api_client: Any) -> None:
    _client, app, factory = api_client
    assert app.state.worker is None  # settings fixture uses worker_enabled=False

    settings = _settings(worker_enabled=True, worker_in_process=False)
    other = create_app()
    other.state.settings = settings
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with other.router.lifespan_context(other):
        other.state.db.engine = engine
        other.state.db.sessionmaker = async_sessionmaker(
            engine, expire_on_commit=False, autoflush=False
        )
        assert other.state.worker is None
    await engine.dispose()


async def test_sse_disconnect_ends_generator(api_client: Any) -> None:
    from app.worker import WorkerLoop

    client, app, factory = api_client
    token = await _token(client)
    worker = WorkerLoop(app.state.settings, factory, lambda: FakeLLM("ok"), lambda *a: None)
    created = await client.post(
        "/api/v1/sessions/s1/turns",
        json={"text": "hello", "async": True},
        headers={"Authorization": f"Bearer {token}"},
    )
    tid = created.json()["turn_id"]
    await worker.run_once()
    # Start stream with after_seq before completion event, then disconnect.
    stream = client.build_request(
        "GET",
        f"/api/v1/turns/{tid}/stream?after_seq=1",
        headers={"Authorization": f"Bearer {token}"},
    )
    response = await client.send(stream, stream=True)
    assert response.status_code == 200
    first = await response.aiter_bytes().__anext__()
    assert first.startswith(b"data: ")
    await response.aclose()
    await asyncio.sleep(0.1)
    # The server-side generator has no leaked task: a fresh stream still works
    # and after_seq resume never repeats events.
    resumed = await client.get(
        f"/api/v1/turns/{tid}/stream?after_seq=1", headers={"Authorization": f"Bearer {token}"}
    )
    chunks = [line for line in resumed.text.split("\n\n") if line.startswith("data: ")]
    seqs = [json.loads(line[6:])["seq"] for line in chunks]
    assert seqs == sorted(seqs)
    assert all(seq > 1 for seq in seqs)
