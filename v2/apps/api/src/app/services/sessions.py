"""Session/message and audit read use cases."""

from __future__ import annotations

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
    ) -> None:
        self.sessions = sessions
        self.messages = messages
        self.audit = audit

    async def list_sessions(self) -> tuple[list[SessionView], int]:
        return await self.sessions.list()

    async def create_session(
        self, session_id: str | None, title: str, kind: str, bot_id: str
    ) -> SessionView:
        from app.core.security import new_id

        sid = (session_id or "").strip() or new_id()
        if await self.sessions.get(sid) is not None:
            raise AppError("conflict", "Session already exists", 409)
        return await self.sessions.create(sid, bot_id=bot_id, title=title, kind=kind)

    async def get_messages(
        self, session_id: str, limit: int, offset: int, q: str
    ) -> tuple[list[MessageView], int]:
        if await self.sessions.get(session_id) is None:
            raise AppError("not_found", "Session not found", 404)
        return await self.messages.list(session_id, limit, offset, q)

    async def list_audit(self, limit: int, offset: int) -> tuple[list[AuditView], int]:
        return await self.audit.list(limit, offset)
