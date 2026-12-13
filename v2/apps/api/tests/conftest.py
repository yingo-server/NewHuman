"""Shared pytest fixtures: in-memory SQLite, schema, and HTTP client."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator

import pytest
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

os.environ["NEWHUMAN_ADMIN_PASSWORD"] = "test-pass"
os.environ["NEWHUMAN_FERNET_KEY"] = Fernet.generate_key().decode()
os.environ["NEWHUMAN_DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["NEWHUMAN_TOKEN_TTL"] = "3600"

from app.core.db import Base  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    app = create_app()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with app.router.lifespan_context(app):
        app.state.db.engine = engine
        app.state.db.sessionmaker = async_sessionmaker(
            engine, expire_on_commit=False, autoflush=False
        )
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as async_client:
            yield async_client
    await engine.dispose()


@pytest.fixture
async def token(client: AsyncClient) -> str:
    response = await client.post("/api/v1/auth/login", json={"password": "test-pass"})
    assert response.status_code == 200, response.text
    return response.json()["token"]


@pytest.fixture
def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
