"""Session and message read route tests (P1)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.adapters.db.models import MessageModel, SessionModel

BASE = datetime(2025, 1, 1, tzinfo=UTC)


async def _seed(client: AsyncClient) -> None:
    engine = client._transport.app.state.db.engine  # type: ignore[attr-defined]
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        session.add(
            SessionModel(
                id="s1",
                bot_id="bot-1",
                title="Group A",
                kind="group",
                created_at=BASE,
                last_active_at=BASE + timedelta(hours=1),
                in_count=3,
                out_count=2,
            )
        )
        session.add(
            SessionModel(
                id="s2",
                bot_id="bot-2",
                title="Private",
                kind="private",
                created_at=BASE,
                last_active_at=BASE + timedelta(hours=2),
            )
        )
        texts = [
            ("m1", "hello world", "Alice"),
            ("m2", "HELLO again", "bob"),
            ("m3", "something else", "Alice"),
            ("m4", "hello once more", "Carol"),
        ]
        for idx, (mid, text, name) in enumerate(texts):
            session.add(
                MessageModel(
                    id=mid,
                    session_id="s1",
                    ts=BASE + timedelta(minutes=idx),
                    direction="in",
                    sender_id=f"u-{name.lower()}",
                    sender_name=name,
                    text=text,
                )
            )
        await session.commit()


async def test_sessions_empty(client: AsyncClient, auth: dict[str, str]) -> None:
    response = await client.get("/api/v1/sessions", headers=auth)
    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0}


async def test_sessions_list(client: AsyncClient, auth: dict[str, str]) -> None:
    await _seed(client)
    response = await client.get("/api/v1/sessions", headers=auth)
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert {item["id"] for item in body["items"]} == {"s1", "s2"}
    first = body["items"][0]
    assert set(first) == {
        "id",
        "bot_id",
        "title",
        "kind",
        "created_at",
        "last_active_at",
        "in_count",
        "out_count",
    }
    # Sorted by last_active_at desc -> s2 first.
    assert body["items"][0]["id"] == "s2"
    assert body["items"][0]["created_at"].endswith("Z")
    s1 = next(item for item in body["items"] if item["id"] == "s1")
    assert s1["in_count"] == 3
    assert s1["out_count"] == 2
    assert s1["kind"] == "group"


async def test_messages_pagination_and_search(client: AsyncClient, auth: dict[str, str]) -> None:
    await _seed(client)
    first = await client.get("/api/v1/sessions/s1/messages?limit=2&offset=0", headers=auth)
    assert first.status_code == 200
    body = first.json()
    assert body["total"] == 4
    assert body["limit"] == 2
    assert body["offset"] == 0
    assert [item["id"] for item in body["items"]] == ["m1", "m2"]
    assert body["items"][0]["ts"] == "2025-01-01T00:00:00Z"

    second = await client.get("/api/v1/sessions/s1/messages?limit=2&offset=2", headers=auth)
    assert [item["id"] for item in second.json()["items"]] == ["m3", "m4"]

    search = await client.get("/api/v1/sessions/s1/messages?q=HELLO", headers=auth)
    assert search.status_code == 200
    assert search.json()["total"] == 3
    assert [item["id"] for item in search.json()["items"]] == ["m1", "m2", "m4"]

    by_sender = await client.get("/api/v1/sessions/s1/messages?q=alice", headers=auth)
    assert by_sender.json()["total"] == 2


async def test_messages_missing_session_404(client: AsyncClient, auth: dict[str, str]) -> None:
    response = await client.get("/api/v1/sessions/nope/messages", headers=auth)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_messages_invalid_pagination(client: AsyncClient, auth: dict[str, str]) -> None:
    await _seed(client)
    for query in ("?limit=0", "?limit=201", "?offset=-1"):
        response = await client.get(f"/api/v1/sessions/s1/messages{query}", headers=auth)
        assert response.status_code == 422, query
        assert response.json()["error"]["code"] == "validation_error"


async def test_protected(client: AsyncClient) -> None:
    assert (await client.get("/api/v1/sessions")).status_code == 401
    assert (await client.get("/api/v1/sessions/s1/messages")).status_code == 401


async def test_create_session_and_conflict(client: AsyncClient, auth: dict[str, str]) -> None:
    resp = await client.post(
        "/api/v1/sessions", json={"title": "群 A", "kind": "group"}, headers=auth
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["title"] == "群 A" and body["kind"] == "group"

    listed = (await client.get("/api/v1/sessions", headers=auth)).json()
    assert any(item["id"] == body["id"] for item in listed["items"])

    dup = await client.post("/api/v1/sessions", json={"id": body["id"]}, headers=auth)
    assert dup.status_code == 409
    assert (await client.post("/api/v1/sessions", json={"kind": "group"})).status_code == 401
