"""Model registry route tests."""

from __future__ import annotations

from httpx import AsyncClient


async def test_model_crud(client: AsyncClient, auth: dict[str, str]) -> None:
    provider = await client.post(
        "/api/v1/providers",
        json={"name": "OpenAI", "base_url": "https://api.openai.com/v1", "kind": "openai"},
        headers=auth,
    )
    assert provider.status_code == 201
    provider_id = provider.json()["id"]

    created = await client.post(
        "/api/v1/models",
        json={"name": "GPT-4o", "provider_id": provider_id, "context_window": 128000},
        headers=auth,
    )
    assert created.status_code == 201
    item = created.json()
    assert item["id"] == "gpt-4o"
    assert item["name"] == "GPT-4o"

    listed = await client.get("/api/v1/models", headers=auth)
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    patched = await client.patch(
        f"/api/v1/models/{item['id']}", json={"label": "Fast"}, headers=auth
    )
    assert patched.status_code == 200
    assert patched.json()["label"] == "Fast"

    deleted = await client.delete(f"/api/v1/models/{item['id']}", headers=auth)
    assert deleted.status_code == 204
    assert (await client.get("/api/v1/models", headers=auth)).json()["total"] == 0


async def test_model_slug_conflict_and_idempotence(
    client: AsyncClient, auth: dict[str, str]
) -> None:
    p1 = await client.post(
        "/api/v1/providers", json={"name": "A", "base_url": "http://a"}, headers=auth
    )
    p2 = await client.post(
        "/api/v1/providers", json={"name": "B", "base_url": "http://b"}, headers=auth
    )
    first = await client.post(
        "/api/v1/models",
        json={"name": "Same Name", "provider_id": p1.json()["id"]},
        headers=auth,
    )
    second = await client.post(
        "/api/v1/models",
        json={"name": "Same Name", "provider_id": p2.json()["id"]},
        headers=auth,
    )
    assert first.json()["id"] == "same-name"
    assert second.json()["id"] == "same-name-2"

    duplicate = await client.post(
        "/api/v1/models",
        json={"name": "Same Name", "provider_id": p1.json()["id"]},
        headers=auth,
    )
    assert duplicate.json()["id"] == first.json()["id"]


async def test_model_error_paths(client: AsyncClient, auth: dict[str, str]) -> None:
    unknown_provider = await client.post(
        "/api/v1/models",
        json={"name": "X", "provider_id": "missing"},
        headers=auth,
    )
    assert unknown_provider.status_code == 404

    missing = await client.patch("/api/v1/models/nope", json={"label": "x"}, headers=auth)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"
