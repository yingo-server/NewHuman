"""Turn routes (PRS TurnCore). Business logic lives in TurnService."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.channel.outbox import OutboxChannelAdapter
from app.adapters.db.repositories import SQLTokenRepository
from app.adapters.db.turn_repositories import (
    SQLIdempotencyRepository,
    SQLOutboxRepository,
    SQLTurnRepository,
)
from app.adapters.llm.openai import OpenAILLMAdapter
from app.api.deps import get_db, get_model_resolver, get_session, get_turn_service, require_auth
from app.core.db import Database
from app.core.errors import AppError
from app.domain.async_turns import is_terminal
from app.services.auth import AuthService
from app.services.turns import TurnService

router = APIRouter(tags=["turns"])


class TurnRequest(BaseModel):
    text: str
    source: Literal["web", "qq", "cli"] = "web"
    mode: Literal["chat", "drill"] = "chat"
    external_id: str | None = None
    async_mode: Annotated[bool, Field(alias="async")] = False

    model_config = ConfigDict(populate_by_name=True)


@router.post("/sessions/{session_id}/turns", response_model=None)
async def run_turn(
    session_id: str,
    payload: TurnRequest,
    service: TurnService = Depends(get_turn_service),
    session: AsyncSession = Depends(get_session),
    resolver: Any = Depends(get_model_resolver),
    _auth: str = Depends(require_auth),
) -> JSONResponse | dict[str, Any]:
    # Channel is an outbound adapter: the default records deliveries in outbox.
    channel = OutboxChannelAdapter(SQLOutboxRepository(session), session_id, "")
    idem = SQLIdempotencyRepository(session)
    try:
        if payload.async_mode:
            turn = await service.enqueue(
                session_id,
                payload.text,
                source=payload.source,
                mode=payload.mode,
                idempotency_key=payload.external_id,
                idempotency=idem,
            )
            return JSONResponse(
                status_code=202,
                content={"turn_id": turn.id, "state": turn.state},
            )
        # Resolve the model only for synchronous turns: an async enqueue must
        # not fail just because the LLM provider is not configured yet.
        _, model, base_url, api_key = await resolver.resolve_ref()
        result = await service.run(
            session_id,
            payload.text,
            source=payload.source,
            mode=payload.mode,
            llm=OpenAILLMAdapter(base_url, api_key, model),
            channel=channel,
            idempotency_key=payload.external_id,
            idempotency=idem,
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
async def get_turn(
    turn_id: str,
    session: AsyncSession = Depends(get_session),
    _auth: str = Depends(require_auth),
) -> dict[str, Any]:
    turn = await SQLTurnRepository(session).get(turn_id)
    if turn is None:
        raise AppError("not_found", "Turn not found", 404)
    return turn.model_dump(mode="json")


@router.get("/turns/{turn_id}/events")
async def get_events(
    turn_id: str,
    after_seq: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),
    _auth: str = Depends(require_auth),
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


# ---------------------------------------------------------------------------
# P3: SSE event stream with after_seq resume and query-token authentication.
# ---------------------------------------------------------------------------


async def _noop() -> None:
    return None


async def _validate_stream_token(request: Request, db: Database, token: str | None) -> None:
    """Validate the bearer credential before the streaming response opens."""
    header = request.headers.get("authorization")
    credential: str | None = None
    if header and header.lower().startswith("bearer "):
        credential = header[7:].strip()
    elif token:
        credential = token
    if not credential:
        raise AppError("unauthorized", "Bearer token required", 401)
    async with db.sessionmaker() as session:
        service = AuthService(
            request.app.state.settings,
            SQLTokenRepository(session),
            _noop,
            _noop,
        )
        await service.validate(credential)


@router.get("/turns/{turn_id}/stream")
async def stream_turn(
    turn_id: str,
    request: Request,
    after_seq: int = Query(default=0, ge=0),
    token: str | None = Query(default=None),
    db: Database = Depends(get_db),
) -> StreamingResponse:
    await _validate_stream_token(request, db, token)

    # 404 must be decided before streaming starts (test client / browser).
    async with db.sessionmaker() as session:
        if await SQLTurnRepository(session).get(turn_id) is None:
            raise AppError("not_found", "Turn not found", 404)

    async def generate() -> AsyncIterator[bytes]:
        seq = after_seq
        completed = False
        idle_terminal_ticks = 0
        heartbeat_at = asyncio.get_running_loop().time() + 15.0
        try:
            while True:
                async with db.sessionmaker() as stream_session:
                    repo = SQLTurnRepository(stream_session)
                    events = await repo.list_events(turn_id, seq)
                    turn = await repo.get(turn_id)
                    if events:
                        for event in events:
                            seq = max(seq, event.seq)
                            payload = {
                                "seq": event.seq,
                                "ts": event.ts,
                                "type": event.type,
                                "payload": event.payload,
                            }
                            yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n".encode()
                            if event.type == "turn.completed":
                                completed = True
                    if completed:
                        break
                    # A terminal state may be committed a few milliseconds
                    # before its final events in another worker transaction.
                    # Give those events one extra poll before closing.
                    if not events and turn is not None and is_terminal(turn.state):
                        idle_terminal_ticks += 1
                        if idle_terminal_ticks >= 2:
                            break
                    else:
                        idle_terminal_ticks = 0
                now = asyncio.get_running_loop().time()
                if now >= heartbeat_at:
                    yield b": ping\n\n"
                    heartbeat_at = now + 15.0
                await asyncio.sleep(0.5)
        except asyncio.CancelledError:
            # Client disconnected: release the generator and DB session cleanly.
            return

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
