"""Runtime channel settings (DB-backed, editable in WebUI) + QQ official adapter."""

from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.adapters.channel.qq_official import (
    QQOfficialChannelAdapter,
    QQOfficialError,
    _token_cache,
)
from app.adapters.db.models import PassiveTokenModel
from app.adapters.db.repositories import SQLSettingRepository
from app.core.config import Settings
from app.core.db import Base
from app.core.security import Cipher
from app.services.settings import SECRET_MASK, load_runtime_settings


async def _session(client: AsyncClient) -> async_sessionmaker:
    engine = client._transport.app.state.db.engine  # type: ignore[attr-defined]
    return async_sessionmaker(engine, expire_on_commit=False)


async def test_channel_settings_schema_and_validation(
    client: AsyncClient, auth: dict[str, str]
) -> None:
    schema = (await client.get("/api/v1/settings/schema", headers=auth)).json()["items"]
    by_key = {item["key"]: item for item in schema}
    assert by_key["channel"]["enum"] == ["outbox", "onebot", "qq_official"]
    assert by_key["qq_app_secret"]["secret"] is True
    assert by_key["onebot_token"]["secret"] is True
    assert by_key["qq_active_message"]["type"] == "boolean"
    assert by_key["qq_active_message"]["default"] is False

    bad_enum = await client.patch(
        "/api/v1/settings", json={"channel": "carrier_pigeon"}, headers=auth
    )
    assert bad_enum.status_code == 422
    bad_bool = await client.patch(
        "/api/v1/settings", json={"qq_active_message": "yes"}, headers=auth
    )
    assert bad_bool.status_code == 422


async def test_secret_settings_are_encrypted_masked_and_keep_on_blank(
    client: AsyncClient, auth: dict[str, str]
) -> None:
    first = await client.patch(
        "/api/v1/settings",
        json={"qq_app_id": "1905424410", "qq_app_secret": "top-secret-value"},
        headers=auth,
    )
    assert first.status_code == 200
    assert first.json()["settings"]["qq_app_secret"] == SECRET_MASK

    # Stored ciphertext is not the plaintext; the runtime loader decrypts it.
    factory = await _session(client)
    async with factory() as session:
        stored = await SQLSettingRepository(session).get_all()
        assert stored["qq_app_secret"] != "top-secret-value"
        assert "top-secret-value" not in str(stored["qq_app_secret"])
        settings = await load_runtime_settings(
            SQLSettingRepository(session),
            client._transport.app.state.cipher,  # type: ignore[attr-defined]
        )
        assert settings["qq_app_secret"] == "top-secret-value"

    # Masked / blank submission leaves the stored secret untouched.
    masked = await client.patch(
        "/api/v1/settings", json={"qq_app_secret": SECRET_MASK}, headers=auth
    )
    assert masked.status_code == 200
    blank = await client.patch("/api/v1/settings", json={"qq_app_secret": ""}, headers=auth)
    assert blank.status_code == 200
    async with factory() as session:
        settings = await load_runtime_settings(
            SQLSettingRepository(session),
            client._transport.app.state.cipher,  # type: ignore[attr-defined]
        )
        assert settings["qq_app_secret"] == "top-secret-value"

    # Read API never returns the secret.
    read = await client.get("/api/v1/settings", headers=auth)
    assert "top-secret-value" not in read.text


async def _qq_session() -> async_sessionmaker:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return async_sessionmaker(engine, expire_on_commit=False)


def _mock_qq_transport(
    calls: list[httpx.Request], *, token_status: int = 200, send_status: int = 200
):
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.url.path.endswith("/getAppAccessToken"):
            if token_status != 200:
                return httpx.Response(token_status, json={"error": "bad"})
            return httpx.Response(200, json={"access_token": "tok-1", "expires_in": "7200"})
        if send_status == 401 and request.headers.get("authorization") == "QQBot tok-1":
            return httpx.Response(401, json={"message": "unauthorized"})
        if send_status != 200:
            return httpx.Response(send_status, json={"message": "boom"})
        return httpx.Response(200, json={"id": "m1", "timestamp": 1})

    return httpx.MockTransport(handler)


async def test_qq_adapter_refuses_without_passive_window() -> None:
    _token_cache.clear()
    factory = await _qq_session()
    calls: list[httpx.Request] = []
    async with factory() as session, httpx.AsyncClient(transport=_mock_qq_transport(calls)) as http:
        adapter = QQOfficialChannelAdapter(
            "app",
            "secret",
            session,
            client=http,
            api_base="https://mock",
            token_url="https://mock/getAppAccessToken",
        )
        with pytest.raises(QQOfficialError) as exc:
            await adapter.send("group-1", "hello")
        assert exc.value.retryable is False
        assert exc.value.code == "passive_window_unavailable"
        assert calls == []


async def test_qq_adapter_passive_reply_uses_msg_id_and_budget() -> None:
    _token_cache.clear()
    factory = await _qq_session()
    calls: list[httpx.Request] = []
    async with factory() as session, httpx.AsyncClient(transport=_mock_qq_transport(calls)) as http:
        session.add(
            PassiveTokenModel(
                session_id="group-1",
                msg_id="msg-abc",
                issued_at=datetime.now(UTC),
                replies_used=0,
            )
        )
        await session.commit()
        adapter = QQOfficialChannelAdapter(
            "app",
            "secret",
            session,
            client=http,
            api_base="https://mock",
            token_url="https://mock/getAppAccessToken",
        )
        await adapter.send("group-1", "你好")
        posts = [c for c in calls if c.url.path.endswith("/v2/groups/group-1/messages")]
        assert len(posts) == 1
        import json as _json

        body = _json.loads(posts[0].content)
        assert body["msg_id"] == "msg-abc"
        assert body["msg_seq"] == 1
        assert posts[0].headers["authorization"] == "QQBot tok-1"
        token_calls = [c for c in calls if c.url.path.endswith("/getAppAccessToken")]
        assert len(token_calls) == 1  # cached across the request
        row = await session.get(PassiveTokenModel, "group-1")
        assert row is not None and row.replies_used == 1


async def test_qq_adapter_active_message_needs_no_passive_token() -> None:
    _token_cache.clear()
    factory = await _qq_session()
    calls: list[httpx.Request] = []
    async with factory() as session, httpx.AsyncClient(transport=_mock_qq_transport(calls)) as http:
        adapter = QQOfficialChannelAdapter(
            "app",
            "secret",
            session,
            active_message=True,
            client=http,
            api_base="https://mock",
            token_url="https://mock/getAppAccessToken",
        )
        await adapter.send("group-2", "主动消息")
        posts = [c for c in calls if c.url.path.endswith("/v2/groups/group-2/messages")]
        assert len(posts) == 1
        import json as _json

        assert "msg_id" not in _json.loads(posts[0].content)


async def test_qq_adapter_401_refreshes_token_and_500_is_retryable() -> None:
    _token_cache.clear()
    factory = await _qq_session()
    calls: list[httpx.Request] = []
    async with (
        factory() as session,
        httpx.AsyncClient(transport=_mock_qq_transport(calls, send_status=401)) as http,
    ):
        session.add(
            PassiveTokenModel(
                session_id="g", msg_id="m", issued_at=datetime.now(UTC), replies_used=0
            )
        )
        await session.commit()
        adapter = QQOfficialChannelAdapter(
            "app",
            "secret",
            session,
            client=http,
            api_base="https://mock",
            token_url="https://mock/getAppAccessToken",
        )
        with pytest.raises(QQOfficialError) as exc:
            await adapter.send("g", "hi")
        assert exc.value.code == "http_401"
        tokens = [c for c in calls if c.url.path.endswith("/getAppAccessToken")]
        assert len(tokens) == 2  # initial + one refresh

    calls.clear()
    _token_cache.clear()
    async with (
        factory() as session,
        httpx.AsyncClient(transport=_mock_qq_transport(calls, send_status=500)) as http,
    ):
        adapter = QQOfficialChannelAdapter(
            "app",
            "secret",
            session,
            active_message=True,
            client=http,
            api_base="https://mock",
            token_url="https://mock/getAppAccessToken",
        )
        with pytest.raises(QQOfficialError) as exc:
            await adapter.send("g", "hi")
        assert exc.value.retryable is True
        assert exc.value.code == "http_500"


async def test_inbound_qq_official_requires_secret_and_is_idempotent(
    client: AsyncClient, auth: dict[str, str]
) -> None:
    body = {"group_openid": "G-1", "member_openid": "U-1", "content": "在吗", "msg_id": "M-1"}
    unset = await client.post("/api/v1/inbound/qq_official", json=body)
    assert unset.status_code == 503

    await client.patch("/api/v1/settings", json={"qq_app_secret": "shh"}, headers=auth)
    wrong = await client.post(
        "/api/v1/inbound/qq_official", json=body, headers={"Authorization": "Bearer nope"}
    )
    assert wrong.status_code == 401

    ok = await client.post(
        "/api/v1/inbound/qq_official",
        json=body,
        headers={"Authorization": "Bearer shh"},
    )
    assert ok.status_code == 202
    first = ok.json()
    assert first["ok"] is True and first.get("turn_id")

    dup = await client.post(
        "/api/v1/inbound/qq_official",
        json=body,
        headers={"Authorization": "Bearer shh"},
    )
    assert dup.status_code == 202
    assert dup.json().get("duplicate") is True

    factory = await _session(client)
    async with factory() as session:
        row = await session.get(PassiveTokenModel, "G-1")
        assert row is not None and row.msg_id == "M-1" and row.replies_used == 0

    sessions = (await client.get("/api/v1/sessions", headers=auth)).json()["items"]
    assert any(item["id"] == "G-1" for item in sessions)


async def test_dynamic_channel_reads_channel_from_db(
    client: AsyncClient, auth: dict[str, str]
) -> None:
    from app.adapters.channel.dynamic import DynamicChannel
    from app.adapters.channel.onebot import OneBotChannelError
    from app.adapters.channel.outbox import OutboxChannelAdapter
    from app.adapters.db.turn_repositories import SQLOutboxRepository

    settings = Settings(
        secret_key="x" * 32,
        admin_password="p",
        fernet_key="MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=",
    )
    factory = await _session(client)
    async with factory() as session:
        cipher = Cipher(settings)
        channel = DynamicChannel(
            settings=settings, session=session, session_id="dyn-1", turn_id="t-1", cipher=cipher
        )
        # Default channel is outbox → simulated delivery adapter works.
        await channel.send("dyn-1", "hi")
        rows = await SQLOutboxRepository(session).list("t-1")
        assert any(r.status == "sent" for r in rows)

        # Switch to onebot without a base_url → explicit not-configured error.
        await client.patch("/api/v1/settings", json={"channel": "onebot"}, headers=auth)
        with pytest.raises(OneBotChannelError):
            await channel.send("dyn-1", "hi")
        await SQLOutboxRepository(session).list("t-1")
        await session.commit()
    assert OutboxChannelAdapter is not None
