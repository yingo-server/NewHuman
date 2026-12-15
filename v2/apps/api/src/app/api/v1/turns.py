"""Turn routes (PRS TurnCore). Business logic lives in TurnService."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.channel.outbox import OutboxChannelAdapter
from app.adapters.db.turn_repositories import (
    SQLIdempotencyRepository,
    SQLOutboxRepository,
    SQLTurnRepository,
)
from app.api.deps import get_llm, get_session, get_turn_service, require_auth
from app.core.errors import AppError
from app.services.turns import TurnService

router = APIRouter(tags=["turns"], dependencies=[Depends(require_auth)])


class TurnRequest(BaseModel):
    text: str
    source: Literal["web", "qq", "cli"] = "web"
    mode: Literal["chat", "drill"] = "chat"
    external_id: str | None = None


@router.post("/sessions/{session_id}/turns")
async def run_turn(
    session_id: str,
    payload: TurnRequest,
    service: TurnService = Depends(get_turn_service),
    llm: Any = Depends(get_llm),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    # Channel is an outbound adapter: the default records deliveries in outbox.
    channel = OutboxChannelAdapter(SQLOutboxRepository(session), session_id, "")
    try:
        result = await service.run(
            session_id,
            payload.text,
            source=payload.source,
            mode=payload.mode,
            llm=llm,
            channel=channel,
            idempotency_key=payload.external_id,
            idempotency=SQLIdempotencyRepository(session),
        )
    except AppError as exc:
        if exc.code == "duplicate":
            return {"duplicate": True, "state": "duplicate"}
        raise
    return {
        "turn_id": result.turn.id,
        "state": result.turn.state,
        "gate": result.gate,
        "delivery": result.delivery,
        "reply_text": result.turn.reply_text,
        "segments": result.segments,
    }


@router.get("/turns/{turn_id}")
async def get_turn(turn_id: str, session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    turn = await SQLTurnRepository(session).get(turn_id)
    if turn is None:
        raise AppError("not_found", "Turn not found", 404)
    return turn.model_dump(mode="json")


@router.get("/turns/{turn_id}/events")
async def get_events(
    turn_id: str,
    after_seq: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    repo = SQLTurnRepository(session)
    if await repo.get(turn_id) is None:
        raise AppError("not_found", "Turn not found", 404)
    events = await repo.list_events(turn_id, after_seq)
    return {
        "items": [
            {
                "seq": event.seq,
                "ts": event.ts,
                "type": event.type,
                "payload": event.payload,
            }
            for event in events
        ],
        "total": len(events),
    }
