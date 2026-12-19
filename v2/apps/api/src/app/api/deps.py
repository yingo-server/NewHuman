"""FastAPI dependency providers (per-request session and services)."""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.media_repository import SQLMediaRepository
from app.adapters.db.repositories import (
    SQLAuditRepository,
    SQLMessageRepository,
    SQLModelRepository,
    SQLProviderRepository,
    SQLSessionRepository,
    SQLSettingRepository,
    SQLTokenRepository,
)
from app.adapters.db.turn_repositories import (
    SQLDialogueRepository,
    SQLLeaseRepository,
    SQLMemoRepository,
    SQLMessageRecentRepository,
    SQLOutboxRepository,
    SQLTurnRepository,
)
from app.adapters.llm.openai import OpenAILLMAdapter
from app.core.db import Database
from app.core.errors import AppError
from app.core.security import Cipher
from app.services.auth import AuthService
from app.services.media import MediaService
from app.services.memos import MemoService
from app.services.models import ModelResolutionService
from app.services.registry import RegistryService
from app.services.sessions import SessionsService
from app.services.settings import SettingsService
from app.services.turns import TurnService

__all__ = [
    "get_cipher",
    "get_db",
    "get_llm",
    "get_media_service",
    "get_memo_service",
    "get_model_resolver",
    "get_registry",
    "get_session",
    "get_sessions_service",
    "get_settings_service",
    "get_turn_service",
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
        uow=session,
    )


async def get_settings_service(
    session: AsyncSession = Depends(get_session),
    cipher: Cipher = Depends(get_cipher),
) -> SettingsService:
    return SettingsService(
        SQLSettingRepository(session),
        session.commit,
        SQLAuditRepository(session),
        cipher=cipher,
    )


async def get_model_resolver(
    session: AsyncSession = Depends(get_session),
    cipher: Cipher = Depends(get_cipher),
) -> ModelResolutionService:
    return ModelResolutionService(
        SQLSettingRepository(session),
        SQLModelRepository(session),
        SQLProviderRepository(session),
        cipher,
    )


async def get_llm(
    resolver: ModelResolutionService = Depends(get_model_resolver),
) -> OpenAILLMAdapter:
    provider_id, model, base_url, api_key = await resolver.resolve_ref()
    return OpenAILLMAdapter(base_url, api_key, model, provider=provider_id or "default")


async def get_turn_service(
    session: AsyncSession = Depends(get_session),
) -> TurnService:
    return TurnService(
        leases=SQLLeaseRepository(session),
        turns=SQLTurnRepository(session),
        events=SQLTurnRepository(session),
        outbox=SQLOutboxRepository(session),
        memos=SQLMemoRepository(session),
        dialogue=SQLDialogueRepository(session),
        recent=SQLMessageRecentRepository(session),
        messages=SQLMessageRepository(session),
        uow=session,
    )


async def get_memo_service(
    session: AsyncSession = Depends(get_session),
) -> MemoService:
    return MemoService(
        SQLMemoRepository(session),
        SQLDialogueRepository(session),
        session,
        SQLAuditRepository(session),
    )


async def get_media_service(
    session: AsyncSession = Depends(get_session),
) -> MediaService:
    return MediaService(SQLMediaRepository(session), session)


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
