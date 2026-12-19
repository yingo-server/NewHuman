"""SQLAlchemy implementations of the repository protocols."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import (
    AdminTokenModel,
    AuditModel,
    MessageModel,
    ModelModel,
    ProviderModel,
    SessionModel,
    SettingModel,
)
from app.core.errors import AppError
from app.core.security import new_id
from app.domain.entities import (
    AuditView,
    MessageView,
    ModelView,
    ProviderKind,
    ProviderView,
    SessionView,
)


def _provider_view(row: ProviderModel, cipher: Any) -> ProviderView:
    return ProviderView(
        id=row.id,
        name=row.name,
        base_url=row.base_url,
        kind=ProviderKind(row.kind),
        has_api_key=bool(row.api_key_enc),
        status=row.status,
    )


def _model_view(row: ModelModel) -> ModelView:
    return ModelView(
        id=row.id,
        name=row.name,
        provider_id=row.provider_id,
        label=row.label,
        context_window=row.context_window,
        status=row.status,
    )


def _session_view(row: SessionModel) -> SessionView:
    return SessionView(
        id=row.id,
        bot_id=row.bot_id,
        title=row.title,
        kind=row.kind,
        created_at=row.created_at,
        last_active_at=row.last_active_at,
        in_count=row.in_count,
        out_count=row.out_count,
    )


def _message_view(row: MessageModel) -> MessageView:
    return MessageView(
        id=row.id,
        session_id=row.session_id,
        ts=row.ts,
        direction=row.direction,
        sender_id=row.sender_id,
        sender_name=row.sender_name,
        text=row.text,
        status=row.status,
    )


def _audit_view(row: AuditModel) -> AuditView:
    return AuditView(
        id=row.id,
        actor=row.actor,
        action=row.action,
        target=row.target,
        created_at=row.created_at,
        secret_value=row.secret_value,
    )


class SQLModelRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, model_id: str) -> ModelView | None:
        row = await self.session.get(ModelModel, model_id)
        return _model_view(row) if row else None

    async def find(self, provider_id: str, name: str) -> ModelView | None:
        result = await self.session.execute(
            select(ModelModel).where(
                ModelModel.provider_id == provider_id,
                ModelModel.name == name,
            )
        )
        row = result.scalar_one_or_none()
        return _model_view(row) if row else None

    async def list_all(self) -> tuple[list[ModelView], int]:
        total = await self.session.scalar(select(func.count(ModelModel.id))) or 0
        rows = (await self.session.scalars(select(ModelModel))).all()
        return [_model_view(r) for r in rows], int(total)

    async def create(self, model: ModelView) -> ModelView:
        row = ModelModel(**model.model_dump())
        self.session.add(row)
        await self.session.flush()
        return _model_view(row)

    async def update(self, model_id: str, patch: dict[str, Any]) -> ModelView:
        row = await self.session.get(ModelModel, model_id)
        if row is None:
            raise AppError("not_found", "Model not found", 404)
        for key, value in patch.items():
            setattr(row, key, value)
        await self.session.flush()
        return _model_view(row)

    async def delete(self, model_id: str) -> None:
        row = await self.session.get(ModelModel, model_id)
        if row is None:
            raise AppError("not_found", "Model not found", 404)
        await self.session.delete(row)
        await self.session.flush()


class SQLProviderRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, provider_id: str) -> ProviderView | None:
        row = await self.session.get(ProviderModel, provider_id)
        return _provider_view(row, None) if row else None

    async def list_all(self) -> tuple[list[ProviderView], int]:
        total = await self.session.scalar(select(func.count(ProviderModel.id))) or 0
        rows = (await self.session.scalars(select(ProviderModel))).all()
        return [_provider_view(r, None) for r in rows], int(total)

    async def create(self, provider: ProviderView, api_key_enc: str) -> ProviderView:
        row = ProviderModel(
            id=provider.id,
            name=provider.name,
            base_url=provider.base_url,
            api_key_enc=api_key_enc,
            kind=provider.kind.value,
            status=provider.status,
        )
        self.session.add(row)
        await self.session.flush()
        return _provider_view(row, None)

    async def encrypted_key(self, provider_id: str) -> str | None:
        row = await self.session.get(ProviderModel, provider_id)
        return row.api_key_enc if row and row.api_key_enc else None

    async def update(
        self, provider_id: str, patch: dict[str, Any], api_key_enc: str | None
    ) -> ProviderView:
        row = await self.session.get(ProviderModel, provider_id)
        if row is None:
            raise AppError("not_found", "Provider not found", 404)
        for key, value in patch.items():
            setattr(row, key, value)
        if api_key_enc is not None:
            row.api_key_enc = api_key_enc
        await self.session.flush()
        return _provider_view(row, None)

    async def delete(self, provider_id: str) -> None:
        row = await self.session.get(ProviderModel, provider_id)
        if row is None:
            raise AppError("not_found", "Provider not found", 404)
        await self.session.delete(row)
        await self.session.flush()


class SQLSettingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_all(self) -> dict[str, object]:
        import json

        rows = (await self.session.scalars(select(SettingModel))).all()
        result: dict[str, object] = {}
        for row in rows:
            try:
                result[row.key] = json.loads(row.value)
            except (ValueError, TypeError):
                result[row.key] = row.value
        return result

    async def upsert_many(self, values: dict[str, object]) -> None:
        import json

        for key, value in values.items():
            row = await self.session.get(SettingModel, key)
            if row is None:
                row = SettingModel(key=key, value=json.dumps(value))
                self.session.add(row)
            else:
                row.value = json.dumps(value)
        await self.session.flush()


class SQLTokenRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, token_hash: str, expires_at: datetime) -> None:
        self.session.add(AdminTokenModel(token_hash=token_hash, expires_at=expires_at))
        await self.session.flush()

    async def exists_valid(self, token_hash: str, now: datetime) -> bool:
        row = await self.session.get(AdminTokenModel, token_hash)
        if row is None:
            return False
        expiry = row.expires_at
        if expiry is not None and expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=UTC)
        return expiry > now

    async def delete(self, token_hash: str) -> bool:
        row = await self.session.get(AdminTokenModel, token_hash)
        if row is None:
            return False
        await self.session.delete(row)
        await self.session.flush()
        return True


class SQLAuditRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def record(self, actor: str, action: str, target: str) -> None:
        self.session.add(
            AuditModel(actor=actor, action=action, target=target, created_at=datetime.now())
        )
        await self.session.flush()

    async def list(self, limit: int, offset: int) -> tuple[list[AuditView], int]:
        total = await self.count()
        rows = (
            await self.session.scalars(
                select(AuditModel).order_by(AuditModel.id.desc()).limit(limit).offset(offset)
            )
        ).all()
        return [_audit_view(row) for row in rows], total

    async def count(self) -> int:
        return int(await self.session.scalar(select(func.count(AuditModel.id))) or 0)


class SQLSessionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list(self) -> tuple[list[SessionView], int]:
        total = await self.count()
        rows = (
            await self.session.scalars(
                select(SessionModel).order_by(SessionModel.last_active_at.desc())
            )
        ).all()
        return [_session_view(row) for row in rows], total

    async def count(self) -> int:
        return int(await self.session.scalar(select(func.count(SessionModel.id))) or 0)

    async def get(self, session_id: str) -> SessionView | None:
        row = await self.session.get(SessionModel, session_id)
        return _session_view(row) if row else None

    async def create(
        self, session_id: str, bot_id: str = "bot", title: str = "", kind: str = "group"
    ) -> SessionView:
        from datetime import datetime

        now = datetime.now()
        row = SessionModel(
            id=session_id,
            bot_id=bot_id,
            title=title or session_id,
            kind=kind,
            created_at=now,
            last_active_at=now,
            in_count=0,
            out_count=0,
        )
        self.session.add(row)
        await self.session.flush()
        return _session_view(row)

    async def ensure(
        self, session_id: str, bot_id: str = "bot", title: str = "", kind: str = "group"
    ) -> SessionView:
        """Get the session or create it on first sight (dialect-safe upsert)."""
        existing = await self.get(session_id)
        if existing is not None:
            return existing
        now = datetime.now(UTC)
        values = {
            "id": session_id,
            "bot_id": bot_id,
            "title": title or session_id,
            "kind": kind,
            "created_at": now,
            "last_active_at": now,
            "in_count": 0,
            "out_count": 0,
        }
        bind = self.session.get_bind()
        maker = pg_insert if bind.dialect.name == "postgresql" else sqlite_insert
        stmt = maker(SessionModel).values(**values).on_conflict_do_nothing(index_elements=["id"])
        await self.session.execute(stmt)
        await self.session.flush()
        row = await self.session.get(SessionModel, session_id)
        assert row is not None
        return _session_view(row)


class SQLMessageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    @staticmethod
    def _with_query(stmt: Select[Any], q: str) -> Select[Any]:
        if q:
            needle = q.lower()
            stmt = stmt.where(
                or_(
                    func.lower(MessageModel.text).contains(needle, autoescape=True),
                    func.lower(MessageModel.sender_name).contains(needle, autoescape=True),
                )
            )
        return stmt

    async def list(
        self, session_id: str, limit: int, offset: int, q: str
    ) -> tuple[list[MessageView], int]:
        total = await self.count(session_id, q)
        stmt = (
            self._with_query(select(MessageModel).where(MessageModel.session_id == session_id), q)
            .order_by(MessageModel.ts.asc())
            .limit(limit)
            .offset(offset)
        )
        rows = (await self.session.scalars(stmt)).all()
        return [_message_view(row) for row in rows], total

    async def count(self, session_id: str, q: str) -> int:
        stmt = self._with_query(
            select(func.count(MessageModel.id)).where(MessageModel.session_id == session_id), q
        )
        return int(await self.session.scalar(stmt) or 0)

    async def append(
        self,
        session_id: str,
        *,
        direction: str,
        text: str,
        sender_id: str = "",
        sender_name: str = "",
        status: str = "sent",
    ) -> MessageView:
        """Append a transcript message and bump the session counters."""
        now = datetime.now(UTC)
        row = MessageModel(
            id=new_id(),
            session_id=session_id,
            ts=now,
            direction=direction,
            sender_id=sender_id,
            sender_name=sender_name,
            text=text,
            status=status,
        )
        self.session.add(row)
        counts: dict[str, Any] = {"last_active_at": now}
        if direction == "in":
            counts["in_count"] = SessionModel.in_count + 1
        elif direction == "out":
            counts["out_count"] = SessionModel.out_count + 1
        await self.session.execute(
            update(SessionModel).where(SessionModel.id == session_id).values(**counts)
        )
        await self.session.flush()
        return _message_view(row)
