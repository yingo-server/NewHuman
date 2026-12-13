"""SQLAlchemy implementations of the repository protocols."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import (
    AdminTokenModel,
    AuditModel,
    ModelModel,
    ProviderModel,
    SettingModel,
)
from app.core.errors import AppError
from app.domain.entities import ModelView, ProviderKind, ProviderView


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
