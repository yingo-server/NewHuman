"""OneBot v11 inbound webhook: turns a QQ message event into a queued turn.

Auth reuses ``NEWHUMAN_ONEBOT_TOKEN`` (Bearer).  A message event creates the
session on first sight, dedupes by ``message_id`` (I8) and enqueues a turn
that the worker executes like any other QQ-sourced turn.
"""

from __future__ import annotations

import hmac
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import PassiveTokenModel
from app.adapters.db.repositories import SQLSessionRepository, SQLSettingRepository
from app.adapters.db.turn_repositories import SQLIdempotencyRepository
from app.api.deps import get_session, get_turn_service
from app.core.errors import AppError
from app.core.security import new_id
from app.services.settings import load_runtime_settings
from app.services.turns import TurnService

router = APIRouter(tags=["inbound"])


def _message_text(payload: dict[str, Any]) -> str:
    message = payload.get("message")
    if isinstance(message, str):
        return message.strip()
    if isinstance(message, list):
        parts: list[str] = []
        for seg in message:
            if isinstance(seg, dict) and seg.get("type") == "text":
                data = seg.get("data") or {}
                text = data.get("text")
                if isinstance(text, str):
                    parts.append(text)
        if parts:
            return "".join(parts).strip()
    raw = payload.get("raw_message")
    return raw.strip() if isinstance(raw, str) else ""


def _bearer(request: Request) -> str:
    header = request.headers.get("authorization") or ""
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return ""


@router.post("/inbound/onebot", status_code=202)
async def onebot_inbound(
    request: Request,
    payload: dict[str, Any],
    session: AsyncSession = Depends(get_session),
    service: TurnService = Depends(get_turn_service),
) -> dict[str, Any]:
    settings = request.app.state.settings
    expected = settings.onebot_token
    if not expected:
        raise AppError("inbound_not_configured", "NEWHUMAN_ONEBOT_TOKEN is not configured", 503)
    if not hmac.compare_digest(_bearer(request), expected):
        raise AppError("unauthorized", "Invalid OneBot token", 401)

    if payload.get("post_type") != "message":
        return {"ok": True, "ignored": True}
    self_id = payload.get("self_id")
    user_id = payload.get("user_id")
    if self_id is not None and user_id is not None and str(self_id) == str(user_id):
        return {"ok": True, "ignored": True}

    message_type = payload.get("message_type")
    if message_type == "group":
        target = payload.get("group_id")
        kind = "group"
    elif message_type == "private":
        target = payload.get("user_id")
        kind = "private"
    else:
        return {"ok": True, "ignored": True}
    if target is None:
        return {"ok": True, "ignored": True}

    session_id = str(target)
    text = _message_text(payload)
    if not text:
        return {"ok": True, "ignored": True}

    await SQLSessionRepository(session).ensure(session_id, kind=kind)
    await session.commit()

    external_id = payload.get("message_id")
    idem = SQLIdempotencyRepository(session)
    try:
        turn = await service.enqueue(
            session_id,
            text,
            turn_id=new_id(),
            source="qq",
            mode="chat",
            idempotency_key=f"onebot:{external_id}" if external_id is not None else None,
            idempotency=idem,
        )
    except AppError as exc:
        if exc.code == "duplicate":
            return {"ok": True, "duplicate": True}
        raise
    return {"ok": True, "turn_id": turn.id, "state": turn.state}


@router.post("/inbound/qq_official", status_code=202)
async def qq_official_inbound(
    request: Request,
    payload: dict[str, Any],
    session: AsyncSession = Depends(get_session),
    service: TurnService = Depends(get_turn_service),
) -> dict[str, Any]:
    """QQ official gateway → v2 turn (Bearer = qq_app_secret from DB settings).

    Records the message id as the passive-reply window for that group, creates
    the session on first sight and enqueues a ``source=qq`` turn (deduped by
    the message id, I8).
    """
    cipher = getattr(request.app.state, "cipher", None)
    cfg = await load_runtime_settings(SQLSettingRepository(session), cipher)
    secret = str(cfg.get("qq_app_secret") or "")
    if not secret:
        raise AppError("inbound_not_configured", "qq_app_secret is not configured", 503)
    if not hmac.compare_digest(_bearer(request), secret):
        raise AppError("unauthorized", "Invalid QQ inbound token", 401)

    group_openid = str(payload.get("group_openid") or "").strip()
    text = str(payload.get("content") or "").strip()
    msg_id = str(payload.get("msg_id") or "").strip()
    if not group_openid or not text:
        return {"ok": True, "ignored": True}

    now = datetime.now(UTC)
    if msg_id:
        token = await session.get(PassiveTokenModel, group_openid)
        if token is None:
            session.add(
                PassiveTokenModel(
                    session_id=group_openid, msg_id=msg_id, issued_at=now, replies_used=0
                )
            )
        else:
            token.msg_id = msg_id
            token.issued_at = now
            token.replies_used = 0
        await session.flush()

    await SQLSessionRepository(session).ensure(group_openid, kind="group")
    await session.commit()

    idem = SQLIdempotencyRepository(session)
    try:
        turn = await service.enqueue(
            group_openid,
            text,
            turn_id=new_id(),
            source="qq",
            mode="chat",
            idempotency_key=f"qq:{msg_id}" if msg_id else None,
            idempotency=idem,
        )
    except AppError as exc:
        if exc.code == "duplicate":
            return {"ok": True, "duplicate": True}
        raise
    return {"ok": True, "turn_id": turn.id, "state": turn.state}
