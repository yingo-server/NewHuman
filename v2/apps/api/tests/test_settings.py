"""Settings route tests."""

from __future__ import annotations

from httpx import AsyncClient


async def test_settings_read_and_patch(client: AsyncClient, auth: dict[str, str]) -> None:
    initial = await client.get("/api/v1/settings", headers=auth)
    assert initial.status_code == 200
    data = initial.json()
    assert "main_model" in data
    assert data["debounce_seconds"] == 3
    assert data["memory_mode"] == "off"

    patched = await client.patch(
        "/api/v1/settings",
        json={"debounce_seconds": 5, "memory_mode": "auto", "unknown_key": 1},
        headers=auth,
    )
    assert patched.status_code == 200
    body = patched.json()
    assert body["ignored"] == ["unknown_key"]
    assert body["settings"]["debounce_seconds"] == 5
    assert body["settings"]["memory_mode"] == "auto"

    reread = await client.get("/api/v1/settings", headers=auth)
    assert reread.json()["debounce_seconds"] == 5


async def test_settings_validation(client: AsyncClient, auth: dict[str, str]) -> None:
    enum_bad = await client.patch("/api/v1/settings", json={"memory_mode": "maybe"}, headers=auth)
    assert enum_bad.status_code == 422
    assert enum_bad.json()["error"]["code"] == "validation_error"

    range_bad = await client.patch(
        "/api/v1/settings", json={"debounce_seconds": 99999}, headers=auth
    )
    assert range_bad.status_code == 422

    type_bad = await client.patch(
        "/api/v1/settings", json={"debounce_seconds": "fast"}, headers=auth
    )
    assert type_bad.status_code == 422
