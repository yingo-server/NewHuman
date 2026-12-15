"""RFC-0002 P1 regression tests: M6 URL guard, M4 tags, M8 drill isolation."""

from __future__ import annotations

from typing import Any

import pytest
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.db import Base
from app.domain.media import is_valid_media_url
from app.main import create_app


@pytest.fixture
async def api_client() -> Any:
    from app.core.config import get_settings

    app = create_app()
    settings = app.state.settings
    saved = (
        settings.database_url,
        settings.admin_password,
        settings.fernet_key,
        settings.worker_enabled,
    )
    settings.database_url = "sqlite+aiosqlite:///:memory:"
    settings.admin_password = "test-pass"
    settings.fernet_key = Fernet.generate_key().decode()
    settings.worker_enabled = False
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    try:
        async with app.router.lifespan_context(app):
            app.state.db.engine = engine
            app.state.db.sessionmaker = factory
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                yield client, app, factory
    finally:
        await engine.dispose()
        (
            settings.database_url,
            settings.admin_password,
            settings.fernet_key,
            settings.worker_enabled,
        ) = saved
        get_settings.cache_clear()


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/x",
        "http://169.254.169.254/latest/meta-data",
        "http://localhost/a",
        "http://10.1.2.3/a.png",
        "http://172.16.0.1/a.png",
        "http://192.168.1.1/a.png",
        "http://[::1]/a.png",
        "http://[fe80::1]/a.png",
        "http://0.0.0.0/a.png",
        "file:///etc/passwd",
    ],
)
def test_private_and_metadata_urls_rejected(url: str) -> None:
    assert not is_valid_media_url(url)


def test_public_media_url_accepted() -> None:
    assert is_valid_media_url("https://cdn.example.com/a.png")


async def test_sticker_tags_and_search(api_client: Any) -> None:
    client, _app, _factory = api_client
    token = (await client.post("/api/v1/auth/login", json={"password": "test-pass"})).json()[
        "token"
    ]
    headers = {"Authorization": f"Bearer {token}"}
    created = await client.post(
        "/api/v1/media",
        json={"session_id": "s1", "url": "https://cdn.example.com/s.gif", "mime": "image/gif"},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    asset_id = created.json()["id"]
    tagged = await client.post(
        f"/api/v1/media/{asset_id}/tags", json={"tag": "情绪"}, headers=headers
    )
    assert tagged.status_code == 201, tagged.text
    assert tagged.json()["source"] == "manual"
    # duplicate tag is idempotent (unique constraint on asset_id+tag)
    again = await client.post(
        f"/api/v1/media/{asset_id}/tags", json={"tag": "情绪"}, headers=headers
    )
    assert again.status_code == 201
    assert again.json()["id"] == tagged.json()["id"]
    auto = await client.post(f"/api/v1/media/{asset_id}/auto-tag", headers=headers)
    assert auto.status_code == 201, auto.text
    assert auto.json()["source"] == "auto"
    assert auto.json()["tag"] == "sticker"
    found = await client.get("/api/v1/media?session_id=s1&tag=情绪", headers=headers)
    assert found.status_code == 200
    assert found.json()["total"] == 1
    assert found.json()["items"][0]["id"] == asset_id
    assert set(found.json()["items"][0]["tags"]) == {"情绪", "sticker"}
    missing = await client.get("/api/v1/media?session_id=s1&tag=nope", headers=headers)
    assert missing.json()["total"] == 0


async def test_drill_media_isolated_and_event_before_terminal(api_client: Any) -> None:
    client, _app, factory = api_client
    token = (await client.post("/api/v1/auth/login", json={"password": "test-pass"})).json()[
        "token"
    ]
    headers = {"Authorization": f"Bearer {token}"}
    created = await client.post(
        "/api/v1/sessions/drill-s/turns",
        json={
            "text": "drill",
            "async": True,
            "mode": "drill",
            "media": ["https://cdn.example.com/a.png"],
        },
        headers=headers,
    )
    assert created.status_code == 202, created.text
    tid = created.json()["turn_id"]
    events = (await client.get(f"/api/v1/turns/{tid}/events", headers=headers)).json()["items"]
    types = [e["type"] for e in events]
    # Event is committed in the same transaction as turn creation (before
    # any terminal event; async enqueue has no terminal event until a worker
    # claims the turn).
    assert types[0] == "turn.queued"
    assert types.index("media.received") > types.index("turn.queued")
    assert any(
        e["type"] == "media.received" and e["payload"].get("scope") == "drill" for e in events
    )
    listed = await client.get("/api/v1/media?session_id=drill-s", headers=headers)
    assert listed.json()["total"] == 0
    included = await client.get(
        "/api/v1/media?session_id=drill-s&include_drill=true", headers=headers
    )
    assert included.json()["total"] == 1
    assert included.json()["items"][0]["scope"] == "drill"
