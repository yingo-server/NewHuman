"""Change audit read routes."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_sessions_service, require_auth
from app.services.sessions import SessionsService

router = APIRouter(prefix="/audit", tags=["audit"], dependencies=[Depends(require_auth)])

Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0)]


@router.get("")
async def list_audit(
    limit: Limit = 50,
    offset: Offset = 0,
    service: SessionsService = Depends(get_sessions_service),
) -> dict[str, Any]:
    items, total = await service.list_audit(limit, offset)
    return {
        "items": [item.model_dump(mode="json") for item in items],
        "total": total,
    }
