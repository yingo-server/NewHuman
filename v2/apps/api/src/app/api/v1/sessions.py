"""Session and message read routes."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.api.deps import get_sessions_service, require_auth
from app.services.sessions import SessionsService

router = APIRouter(prefix="/sessions", tags=["sessions"], dependencies=[Depends(require_auth)])

Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0)]


class SessionCreateRequest(BaseModel):
    id: str | None = Field(default=None, max_length=200)
    title: str = Field(default="", max_length=200)
    kind: str = Field(default="group", pattern="^(group|private)$")
    bot_id: str = Field(default="bot", max_length=200)


@router.post("", status_code=201)
async def create_session(
    payload: SessionCreateRequest, service: SessionsService = Depends(get_sessions_service)
) -> dict[str, Any]:
    created = await service.create_session(payload.id, payload.title, payload.kind, payload.bot_id)
    session = getattr(service.sessions, "session", None)
    if session is not None:
        await session.commit()
    return created.model_dump(mode="json")


@router.get("")
async def list_sessions(service: SessionsService = Depends(get_sessions_service)) -> dict[str, Any]:
    items, total = await service.list_sessions()
    return {
        "items": [item.model_dump(mode="json") for item in items],
        "total": total,
    }


@router.get("/{session_id}/messages")
async def get_messages(
    session_id: str,
    limit: Limit = 50,
    offset: Offset = 0,
    q: str = "",
    service: SessionsService = Depends(get_sessions_service),
) -> dict[str, Any]:
    items, total = await service.get_messages(session_id, limit, offset, q)
    return {
        "items": [item.model_dump(mode="json") for item in items],
        "total": total,
        "limit": limit,
        "offset": offset,
    }
