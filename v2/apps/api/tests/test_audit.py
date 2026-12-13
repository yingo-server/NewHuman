"""Audit list and settings-schema route tests (P1)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.adapters.db.models import AuditModel
from app.domain.entities import SETTINGS_SCHEMA

BASE = datetime(2025, 1, 1, tzinfo=UTC)


async def _seed_audit(client: AsyncClient) -> None:
    engine = client._transport.app.state.db.engine  # type: ignore[attr-defined]
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        for idx in range(3):
            session.add(
                AuditModel(
                    actor="admin",
                    action=f"model.create.{idx}",
                    target=f"model-{idx}",
                    created_at=BASE + timedelta(minutes=idx),
                    secret_value=(idx == 1),
                )
            )
        await session.commit()


async def test_audit_empty(client: AsyncClient, auth: dict[str, str]) -> None:
    response = await client.get("/api/v1/audit", headers=auth)
    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0}


async def test_audit_list(client: AsyncClient, auth: dict[str, str]) -> None:
    await _seed_audit(client)
    response = await client.get("/api/v1/audit?limit=2&offset=0", headers=auth)
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert len(body["items"]) == 2
    assert set(body["items"][0]) == {
        "id",
        "actor",
        "action",
        "target",
        "created_at",
        "secret_value",
    }
    # Ordered newest first.
    assert [item["action"] for item in body["items"]] == ["model.create.2", "model.create.1"]
    assert body["items"][1]["secret_value"] is True
    assert body["items"][0]["created_at"].endswith("Z")

    second = await client.get("/api/v1/audit?limit=2&offset=2", headers=auth)
    assert [item["action"] for item in second.json()["items"]] == ["model.create.0"]


async def test_audit_invalid_pagination(client: AsyncClient, auth: dict[str, str]) -> None:
    for query in ("?limit=0", "?limit=201", "?offset=-1"):
        response = await client.get(f"/api/v1/audit{query}", headers=auth)
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "validation_error"


async def test_audit_protected(client: AsyncClient) -> None:
    assert (await client.get("/api/v1/audit")).status_code == 401


async def test_settings_schema_shape(client: AsyncClient, auth: dict[str, str]) -> None:
    response = await client.get("/api/v1/settings/schema", headers=auth)
    assert response.status_code == 200
    items = response.json()["items"]
    assert {item["key"] for item in items} == set(SETTINGS_SCHEMA)
    by_key = {item["key"]: item for item in items}
    assert by_key["debounce_seconds"]["type"] == "number"
    assert by_key["debounce_seconds"]["ge"] == 0
    assert by_key["debounce_seconds"]["le"] == 3600
    assert by_key["memory_mode"]["type"] == "string"
    assert set(by_key["memory_mode"]["enum"]) == {"off", "manual", "auto"}
    assert all({"key", "type", "default", "enum", "ge", "le"} <= set(item) for item in items)


async def test_settings_schema_protected(client: AsyncClient) -> None:
    assert (await client.get("/api/v1/settings/schema")).status_code == 401
