"""PostgreSQL integration tests.

Skipped unless NEWHUMAN_TEST_PG_URL points at a reachable PostgreSQL database
(CI provides postgres:16).  These tests exist because the production dialect is
PostgreSQL while the unit suite runs on SQLite: dialect-specific SQL
(idempotency claim, lease ON CONFLICT ... DO UPDATE) must be exercised against
the real dialect.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.db.turn_repositories import (
    SQLIdempotencyRepository,
    SQLLeaseRepository,
)
from app.core.db import Base

PG_URL = os.getenv("NEWHUMAN_TEST_PG_URL", "")

pytestmark = pytest.mark.skipif(
    not PG_URL, reason="NEWHUMAN_TEST_PG_URL is not set; skipping PostgreSQL integration tests"
)


@pytest.fixture
async def pg_sessionmaker() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(PG_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    try:
        yield maker
    finally:
        await engine.dispose()


async def test_idempotency_claim_is_unique_on_postgres(
    pg_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    async with pg_sessionmaker() as session:
        repo = SQLIdempotencyRepository(session)
        assert await repo.claim("qq:bot", "m1") is True
        assert await repo.claim("qq:bot", "m1") is False
        await session.commit()


async def test_lease_acquire_and_fencing_on_postgres(
    pg_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    async with pg_sessionmaker() as first:
        assert await SQLLeaseRepository(first).acquire("s1", ttl=60, owner="a") is not None
        await first.commit()
    async with pg_sessionmaker() as second:
        # Live lease blocks a second owner.
        assert await SQLLeaseRepository(second).acquire("s1", ttl=60, owner="b") is None
        await second.commit()
    async with pg_sessionmaker() as third:
        # A zero-ttl lease is already expired, so another owner can preempt it.
        assert await SQLLeaseRepository(third).acquire("s2", ttl=0, owner="b") is not None
        await third.commit()
    async with pg_sessionmaker() as fourth:
        assert await SQLLeaseRepository(fourth).acquire("s2", ttl=60, owner="c") is not None
        await fourth.commit()
