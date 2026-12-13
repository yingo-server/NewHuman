"""FastAPI dependency providers (per-request session and services)."""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.repositories import (
    SQLAuditRepository,
    SQLMessageRepository,
    SQLModelRepository,
    SQLProviderRepository,
    SQLSessionRepository,
    SQLSettingRepository,
    SQLTokenRepository,
)
from app.core.db import Database
from app.core.errors import AppError
from app.core.security import Cipher
from app.services.auth import AuthService
from app.services.registry import RegistryService
from app.services.sessions import SessionsService
from app.services.settings import SettingsService

__all__ = [
    "get_cipher",
    "get_db",
    "get_registry",
    "get_session",
    "get_sessions_service",
    "get_settings_service",
    "require_auth",
]


async def get_db(request: Request) -> Database:
    return request.app.state.db


async def get_session(db: Database = Depends(get_db)) -> AsyncIterator[AsyncSession]:
    async with db.session() as session:
        yield session


async def get_cipher(request: Request) -> Cipher:
    return request.app.state.cipher


async def get_auth_service(
    request: Request, session: AsyncSession = Depends(get_session)
) -> AuthService:
    return AuthService(
        request.app.state.settings,
        SQLTokenRepository(session),
        session.commit,
        session.rollback,
    )


async def get_registry(
    session: AsyncSession = Depends(get_session),
    cipher: Cipher = Depends(get_cipher),
) -> RegistryService:
    return RegistryService(
        SQLModelRepository(session),
        SQLProviderRepository(session),
        SQLAuditRepository(session),
        cipher,
        session,
    )


async def get_sessions_service(
    session: AsyncSession = Depends(get_session),
) -> SessionsService:
    return SessionsService(
        SQLSessionRepository(session),
        SQLMessageRepository(session),
        SQLAuditRepository(session),
    )


async def get_settings_service(
    session: AsyncSession = Depends(get_session),
) -> SettingsService:
    return SettingsService(SQLSettingRepository(session), session.commit)


async def require_auth(
    authorization: str | None = Header(default=None),
    service: AuthService = Depends(get_auth_service),
) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise AppError("unauthorized", "Bearer token required", 401)
    token = authorization[7:].strip()
    if not token:
        raise AppError("unauthorized", "Bearer token required", 401)
    await service.validate(token)
    return token
