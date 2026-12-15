"""Media API (RFC-0002 M0/M1 foundation)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_media_service, require_auth
from app.domain.media import MediaPayload
from app.services.media import MediaService

router = APIRouter(prefix="/media", tags=["media"], dependencies=[Depends(require_auth)])

Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0)]


@router.post("", status_code=201)
async def register_media(
    payload: MediaPayload, service: MediaService = Depends(get_media_service)
) -> dict[str, Any]:
    return await service.register(payload.model_dump())


@router.get("")
async def list_media(
    session_id: str,
    kind: str | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
    service: MediaService = Depends(get_media_service),
) -> dict[str, Any]:
    return await service.list_media(session_id, kind, limit, offset)
