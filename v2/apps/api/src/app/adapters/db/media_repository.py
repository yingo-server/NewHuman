"""SQLAlchemy implementation of the RFC-0002 MediaStore port."""

from __future__ import annotations

import builtins
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import MediaAssetModel, StickerTagModel
from app.core.security import new_id


def _view(row: MediaAssetModel, tags: list[str] | None = None) -> dict[str, Any]:
    try:
        meta = json.loads(row.meta_json or "{}")
        if not isinstance(meta, dict):
            meta = {}
    except (ValueError, TypeError):
        meta = {}
    result: dict[str, Any] = {
        "id": row.id,
        "session_id": row.session_id,
        "message_id": row.message_id,
        "kind": row.kind,
        "source_url": row.source_url,
        "mime": row.mime,
        "width": row.width,
        "height": row.height,
        "sha256": row.sha256,
        "scope": row.scope,
        "status": row.status,
        "meta": meta,
        "created_at": row.created_at.replace(tzinfo=UTC).isoformat()
        if row.created_at and row.created_at.tzinfo is None
        else row.created_at.isoformat(),
    }
    if tags is not None:
        result["tags"] = tags
    return result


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
            scope=data.get("scope", "global"),
            status=data.get("status", "pending"),
            meta_json=json.dumps(data.get("meta", {}), ensure_ascii=False),
            created_at=data.get("created_at") or datetime.now(UTC),
        )
        self.session.add(row)
        await self.session.flush()
        return _view(row)

    async def get(self, asset_id: str) -> dict[str, Any] | None:
        row = await self.session.get(MediaAssetModel, asset_id)
        return _view(row, await self.tags(asset_id)) if row else None

    async def list(
        self,
        session_id: str,
        kind: str | None = None,
        limit: int = 50,
        offset: int = 0,
        *,
        tag: str | None = None,
        include_drill: bool = False,
        exclude_scope: str | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        stmt = select(MediaAssetModel).where(MediaAssetModel.session_id == session_id)
        if kind:
            stmt = stmt.where(MediaAssetModel.kind == kind)
        if tag is not None:
            tagged = select(StickerTagModel.asset_id).where(StickerTagModel.tag == tag)
            stmt = stmt.where(MediaAssetModel.id.in_(tagged))
        if exclude_scope is None and not include_drill:
            # M8: drill media never enters the global searchable library.
            # Compare by exclusion (rather than == "global") so legacy rows
            # written with the old "normal" default remain searchable.
            exclude_scope = "drill"
        if exclude_scope is not None:
            stmt = stmt.where(MediaAssetModel.scope != exclude_scope)
        total = int(
            await self.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        )
        rows = (
            await self.session.scalars(
                stmt.order_by(MediaAssetModel.created_at.asc()).limit(limit).offset(offset)
            )
        ).all()
        return [_view(row, await self.tags(row.id)) for row in rows], total

    async def attach_to_message(self, asset_id: str, message_id: str) -> dict[str, Any] | None:
        await self.session.execute(
            update(MediaAssetModel)
            .where(MediaAssetModel.id == asset_id)
            .values(message_id=message_id)
        )
        await self.session.flush()
        return await self.get(asset_id)

    async def tags(self, asset_id: str) -> builtins.list[str]:  # type: ignore[valid-type]
        rows = (
            await self.session.scalars(
                select(StickerTagModel.tag)
                .where(StickerTagModel.asset_id == asset_id)
                .order_by(StickerTagModel.created_at.asc(), StickerTagModel.tag.asc())
            )
        ).all()
        return list(rows)

    async def add_tag(  # type: ignore[valid-type]
        self, asset_id: str, tag: str, source: str = "manual"
    ) -> dict[str, Any] | None:
        if await self.session.get(MediaAssetModel, asset_id) is None:
            return None
        existing = (
            await self.session.scalars(
                select(StickerTagModel).where(
                    StickerTagModel.asset_id == asset_id, StickerTagModel.tag == tag
                )
            )
        ).first()
        if existing is not None:
            return {
                "id": existing.id,
                "asset_id": existing.asset_id,
                "tag": existing.tag,
                "source": existing.source,
            }
        row = StickerTagModel(
            id=f"tag-{new_id()}",
            asset_id=asset_id,
            tag=tag,
            source=source,
            created_at=datetime.now(UTC),
        )
        try:
            async with self.session.begin_nested():  # SAVEPOINT: keep the outer UoW
                self.session.add(row)
                await self.session.flush()
        except IntegrityError:  # concurrent duplicate claim — idempotent
            existing = (
                await self.session.scalars(
                    select(StickerTagModel).where(
                        StickerTagModel.asset_id == asset_id, StickerTagModel.tag == tag
                    )
                )
            ).first()
            if existing is not None:
                return {
                    "id": existing.id,
                    "asset_id": existing.asset_id,
                    "tag": existing.tag,
                    "source": existing.source,
                }
            raise
        return {
            "id": row.id,
            "asset_id": row.asset_id,
            "tag": row.tag,
            "source": row.source,
        }

    async def list_tags(self, asset_id: str) -> builtins.list[str]:
        """Return all tags attached to an asset (M4)."""
        return await self.tags(asset_id)

    async def search_by_tag(
        self,
        tag: str,
        session_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
        *,
        include_drill: bool = False,
    ) -> tuple[builtins.list[dict[str, Any]], int]:
        """Search assets by tag, excluding drill scope by default (M4/M8)."""
        if session_id is None:
            tagged = select(StickerTagModel.asset_id).where(StickerTagModel.tag == tag)
            stmt = select(MediaAssetModel).where(MediaAssetModel.id.in_(tagged))
            if not include_drill:
                stmt = stmt.where(MediaAssetModel.scope != "drill")
            total = int(
                await self.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
            )
            rows = (
                await self.session.scalars(
                    stmt.order_by(MediaAssetModel.created_at.asc()).limit(limit).offset(offset)
                )
            ).all()
            return [_view(row, await self.tags(row.id)) for row in rows], total
        return await self.list(
            session_id, limit=limit, offset=offset, tag=tag, include_drill=include_drill
        )
