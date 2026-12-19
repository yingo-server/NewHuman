"""Session/message and audit read use cases."""

from __future__ import annotations

from typing import Any

from sqlalchemy.exc import IntegrityError

from app.core.errors import AppError
from app.domain.entities import AuditView, MessageView, SessionView
from app.ports.repositories import (
    AuditRepository,
    MessageRepository,
    SessionRepository,
)


class SessionsService:
    def __init__(
        self,
        sessions: SessionRepository,
        messages: MessageRepository,
        audit: AuditRepository,
        uow: Any = None,
    ) -> None:
        self.sessions = sessions
        self.messages = messages
        self.audit = audit
        self.uow = uow

    async def list_sessions(self) -> tuple[list[SessionView], int]:
        return await self.sessions.list()

    async def create_session(
        self, session_id: str | None, title: str, kind: str, bot_id: str
    ) -> SessionView:
        from app.core.security import new_id

        sid = (session_id or "").strip() or new_id()
        if await self.sessions.get(sid) is not None:
            raise AppError("conflict", "Session already exists", 409)
        try:
            created = await self.sessions.create(sid, bot_id=bot_id, title=title, kind=kind)
        except IntegrityError:
            if self.uow is not None:
                await self.uow.rollback()
            raise AppError("conflict", "Session already exists", 409) from None
        if self.uow is not None:
            await self.uow.commit()
        return created

    async def get_messages(
        self, session_id: str, limit: int, offset: int, q: str
    ) -> tuple[list[MessageView], int]:
        if await self.sessions.get(session_id) is None:
            raise AppError("not_found", "Session not found", 404)
        return await self.messages.list(session_id, limit, offset, q)

    async def list_audit(self, limit: int, offset: int) -> tuple[list[AuditView], int]:
        return await self.audit.list(limit, offset)
