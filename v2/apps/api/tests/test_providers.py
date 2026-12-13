"""Provider route tests, including encryption/no-echo behaviour."""

from __future__ import annotations

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.adapters.db.models import ProviderModel


async def test_provider_crud_and_secret(client: AsyncClient, auth: dict[str, str]) -> None:
    created = await client.post(
        "/api/v1/providers",
        json={
            "name": "OpenAI",
            "base_url": "https://api.openai.com/v1",
            "api_key": "sk-super-secret-value",
            "kind": "openai",
        },
        headers=auth,
    )
    assert created.status_code == 201
    item = created.json()
    assert item["has_api_key"] is True
    assert "api_key" not in item
    assert "sk-super-secret-value" not in created.text

    listed = await client.get("/api/v1/providers", headers=auth)
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["has_api_key"] is True
    assert "sk-super-secret-value" not in listed.text

    patched = await client.patch(
        f"/api/v1/providers/{item['id']}", json={"api_key": ""}, headers=auth
    )
    assert patched.status_code == 200
    assert patched.json()["has_api_key"] is True

    deleted = await client.delete(f"/api/v1/providers/{item['id']}", headers=auth)
    assert deleted.status_code == 204


async def test_provider_secret_is_encrypted_at_rest(
    client: AsyncClient, auth: dict[str, str]
) -> None:
    created = await client.post(
        "/api/v1/providers",
        json={"name": "X", "base_url": "http://x", "api_key": "plaintext-secret"},
        headers=auth,
    )
    provider_id = created.json()["id"]
    engine = client._transport.app.state.db.engine  # type: ignore[attr-defined]
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        row = (await session.scalars(select(ProviderModel))).one()
        assert row.api_key_enc
        assert "plaintext-secret" not in row.api_key_enc
        assert row.id == provider_id

    stored = await client.get("/api/v1/providers", headers=auth)
    assert "plaintext-secret" not in stored.text


async def test_provider_error_paths(client: AsyncClient, auth: dict[str, str]) -> None:
    invalid_kind = await client.post(
        "/api/v1/providers",
        json={"name": "X", "base_url": "http://x", "kind": "bogus"},
        headers=auth,
    )
    assert invalid_kind.status_code == 422
    assert invalid_kind.json()["error"]["code"] == "validation_error"

    missing = await client.delete("/api/v1/providers/nope", headers=auth)
    assert missing.status_code == 404
