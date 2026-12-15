"""MediaService — validate, register, classify and query media assets."""

from __future__ import annotations

from typing import Any

from app.adapters.db.media_repository import SQLMediaRepository
from app.core.errors import AppError
from app.core.security import new_id
from app.domain.media import MediaKind, classify_media, is_valid_media_url


class MediaService:
    def __init__(self, media: SQLMediaRepository, uow: Any = None) -> None:
        self.media = media
        self.uow = uow

    async def register(
        self, payload: dict[str, Any], *, scope: str = "global", commit: bool = True
    ) -> dict[str, Any]:
        url = str(payload.get("url") or "")
        if not is_valid_media_url(url):
            raise AppError(
                "validation_error", "url must be an absolute http(s) URL with a public host", 422
            )
        mime = str(payload.get("mime") or "")
        filename = str(payload.get("filename") or "")
        if len(mime) > 200 or len(filename) > 1000:
            raise AppError("validation_error", "mime/filename too long", 422)
        kind = payload.get("kind") or classify_media(url, mime, filename)
        if kind not in {"image", "sticker", "file", "unknown"}:
            raise AppError("validation_error", "invalid media kind", 422)
        if scope not in {"global", "drill"}:
            raise AppError("validation_error", "invalid media scope", 422)
        asset = await self.media.add(
            {
                "id": new_id(),
                "session_id": payload["session_id"],
                "message_id": payload.get("message_id"),
                "kind": kind,
                "source_url": url,
                "mime": mime,
                "width": payload.get("width"),
                "height": payload.get("height"),
                "sha256": payload.get("sha256"),
                "scope": scope,
                "status": "pending",
                "meta": {
                    **(payload.get("meta") or {}),
                    "filename": filename,
                    "classified_by": "explicit" if payload.get("kind") else "rule",
                },
            }
        )
        if commit and self.uow is not None:
            await self.uow.commit()
        return asset

    async def list_media(
        self,
        session_id: str,
        kind: str | None = None,
        limit: int = 50,
        offset: int = 0,
        *,
        tag: str | None = None,
        include_drill: bool = False,
    ) -> dict[str, Any]:
        if kind is not None and kind not in {"image", "sticker", "file", "unknown"}:
            raise AppError("validation_error", "invalid media kind", 422)
        items, total = await self.media.list(
            session_id, kind, limit, offset, tag=tag, include_drill=include_drill
        )
        return {"items": items, "total": total}

    async def attach_to_message(self, media_id: str, message_id: str) -> dict[str, Any]:
        asset = await self.media.attach_to_message(media_id, message_id)
        if asset is None:
            raise AppError("not_found", "Media asset not found", 404)
        if self.uow is not None:
            await self.uow.commit()
        return asset

    async def add_tag(
        self, asset_id: str, tag: str, *, source: str = "manual", commit: bool = True
    ) -> dict[str, Any]:
        cleaned = (tag or "").strip()
        if not cleaned or len(cleaned) > 64:
            raise AppError("validation_error", "tag must be 1-64 characters", 422)
        if source not in {"auto", "manual"}:
            raise AppError("validation_error", "invalid tag source", 422)
        result = await self.media.add_tag(asset_id, cleaned, source)
        if result is None:
            raise AppError("not_found", "Media asset not found", 404)
        if commit and self.uow is not None:
            await self.uow.commit()
        return result

    async def list_tags(self, asset_id: str) -> list[str]:
        """Return the tags attached to an asset (M4)."""
        return await self.media.list_tags(asset_id)

    async def auto_tag(self, asset_id: str) -> dict[str, Any]:
        asset = await self.media.get(asset_id)
        if asset is None:
            raise AppError("not_found", "Media asset not found", 404)
        if asset["kind"] != MediaKind.sticker:
            raise AppError("validation_error", "auto-tag only applies to stickers", 422)
        result = await self.add_tag(asset_id, "sticker", source="auto")
        if asset["kind"] == MediaKind.sticker and not asset.get("tags"):
            # M4: even auto-created tags are immediately searchable.
            await self.add_tag(asset_id, "untagged", source="auto")
        return result
