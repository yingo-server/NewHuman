# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 New Human
"""Memo approval routes."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from newhuman.store.repo import all_pending_memos
from newhuman.web.state import get_app, notify, settings

router = APIRouter()


@router.get("/api/memos")
def memos():
    items = all_pending_memos(settings.data_root)
    return {"memos": items, "unread": sum(1 for m in items if not m.get("read"))}


@router.post("/api/memos/{bot_id}/{group_id}/{memo_id}/read")
def memo_read(bot_id: str, group_id: str, memo_id: str):
    get_app(bot_id).repo.mark_memo_read(group_id, memo_id)
    return {"ok": True}


@router.post("/api/memos/{bot_id}/{group_id}/{memo_id}/approve")
async def memo_approve(bot_id: str, group_id: str, memo_id: str, request: Request):
    body = await request.json()
    suggested = (body.get("suggested") or "").strip()
    if not suggested:
        raise HTTPException(400, "这条备忘没有建议内容，无法写入人格。")
    memo = get_app(bot_id).approve_memo(group_id, memo_id, suggested)
    if not memo:
        raise HTTPException(404, "这条备忘不存在，或已经处理过了。")
    notify(group_id)
    return {"ok": True, "memo": memo}


@router.post("/api/memos/{bot_id}/{group_id}/{memo_id}/reject")
def memo_reject(bot_id: str, group_id: str, memo_id: str):
    memo = get_app(bot_id).reject_memo(group_id, memo_id)
    if not memo:
        raise HTTPException(404, "这条备忘已经处理过了。")
    return {"ok": True}


