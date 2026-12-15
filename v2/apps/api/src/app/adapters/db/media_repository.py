"""SQLAlchemy implementation of the RFC-0002 MediaStore port."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import MediaAssetModel


def _view(row: MediaAssetModel) -> dict[str, Any]:
    try:
        meta = json.loads(row.meta_json or "{}")
        if not isinstance(meta, dict):
            meta = {}
    except (ValueError, TypeError):
        meta = {}
    return {
        "id": row.id,
        "session_id": row.session_id,
        "message_id": row.message_id,
        "kind": row.kind,
        "source_url": row.source_url,
        "mime": row.mime,
        "width": row.width,
        "height": row.height,
        "sha256": row.sha256,
        "status": row.status,
        "meta": meta,
        "created_at": row.created_at.replace(tzinfo=UTC).isoformat()
        if row.created_at and row.created_at.tzinfo is None
        else row.created_at.isoformat(),
    }


class SQLMediaRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, data: dict[str, Any]) -> dict[str, Any]:
        # M2: reuse an existing asset when a sha256 is supplied for the session.
        sha = data.get("sha256")
        if sha:
            existing = (
                await self.session.scalars(
                    select(MediaAssetModel).where(
                        MediaAssetModel.session_id == data["session_id"],
                        MediaAssetModel.sha256 == sha,
                    )
                )
            ).first()
            if existing is not None:
                return _view(existing)
        row = MediaAssetModel(
            id=data["id"],
            session_id=data["session_id"],
            message_id=data.get("message_id"),
            kind=data.get("kind", "unknown"),
            source_url=data["source_url"],
            mime=data.get("mime", ""),
            width=data.get("width"),
            height=data.get("height"),
            sha256=sha,
            status=data.get("status", "pending"),
            meta_json=json.dumps(data.get("meta", {}), ensure_ascii=False),
            created_at=data.get("created_at") or datetime.now(UTC),
        )
        self.session.add(row)
        await self.session.flush()
        return _view(row)

    async def get(self, asset_id: str) -> dict[str, Any] | None:
        row = await self.session.get(MediaAssetModel, asset_id)
        return _view(row) if row else None

    async def list(
        self, session_id: str, kind: str | None = None, limit: int = 50, offset: int = 0
    ) -> tuple[list[dict[str, Any]], int]:
        stmt = select(MediaAssetModel).where(MediaAssetModel.session_id == session_id)
        if kind:
            stmt = stmt.where(MediaAssetModel.kind == kind)
        total = int(
            await self.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        )
        rows = (
            await self.session.scalars(
                stmt.order_by(MediaAssetModel.created_at.asc()).limit(limit).offset(offset)
            )
        ).all()
        return [_view(row) for row in rows], total

    async def attach_to_message(self, asset_id: str, message_id: str) -> dict[str, Any] | None:
        await self.session.execute(
            update(MediaAssetModel)
            .where(MediaAssetModel.id == asset_id)
            .values(message_id=message_id)
        )
        await self.session.flush()
        return await self.get(asset_id)
