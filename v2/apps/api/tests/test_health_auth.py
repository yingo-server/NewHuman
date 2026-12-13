"""Health and authentication route tests."""

from __future__ import annotations

from httpx import AsyncClient

from tests.conftest import auth  # noqa: F401


async def test_health_ok(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "ok"}
    assert response.headers["x-request-id"]


async def test_login_wrong_password(client: AsyncClient) -> None:
    response = await client.post("/api/v1/auth/login", json={"password": "wrong-password"})
    assert response.status_code == 401
    body = response.json()
    assert body["error"]["code"] == "invalid_credentials"
    assert body["error"]["request_id"]


async def test_login_logout_roundtrip(client: AsyncClient) -> None:
    response = await client.post("/api/v1/auth/login", json={"password": "test-pass"})
    assert response.status_code == 200
    token = response.json()["token"]
    assert response.json()["expires_at"]

    protected = await client.get("/api/v1/models", headers={"Authorization": f"Bearer {token}"})
    assert protected.status_code == 200

    logout = await client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert logout.status_code == 200
    revoked = await client.get("/api/v1/models", headers={"Authorization": f"Bearer {token}"})
    assert revoked.status_code == 401


async def test_protected_requires_bearer(client: AsyncClient) -> None:
    response = await client.get("/api/v1/models")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"
