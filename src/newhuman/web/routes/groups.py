# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""Session read routes. Kept out of web_server so the app shell stays thin."""
from __future__ import annotations

import asyncio
import hmac
import json
import logging
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from newhuman.store.repo import iter_bot_repos
from newhuman.web.state import get_app, notify, settings

router = APIRouter()
log = logging.getLogger("newhuman.web.groups")


@router.get("/api/groups")
def groups():
    out = []
    for bot_id, repo in iter_bot_repos(settings.data_root):
        for g in repo.groups():
            out.append({**g, "bot_id": bot_id, **repo.count_messages(g["group_id"])})
    return {"groups": out}


@router.post("/api/groups/{bot_id}/{group_id}/note")
def set_note(bot_id: str, group_id: str, note: str = ""):
    repo = get_app(bot_id).repo
    repo.ensure_group(group_id)
    repo.set_note(group_id, note)
    notify(group_id)
    return {"ok": True}


@router.get("/api/groups/{bot_id}/{group_id}/messages")
def messages(bot_id: str, group_id: str, limit: int = 200,
             offset: int = 0, query: str = ""):
    repo = get_app(bot_id).repo
    page = repo.messages_page(group_id, offset=offset, limit=limit, query=query)
    return {"group": repo.group_meta(group_id), **page}


@router.get("/api/groups/{bot_id}/{group_id}/turn/{turn_id}")
def turn_detail(bot_id: str, group_id: str, turn_id: str):
    import glob

    repo = get_app(bot_id).repo
    for path in sorted(glob.glob(str(repo.gdir(group_id) / "debug-*.json")), reverse=True):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        for turn in data.get("turns", []):
            if turn.get("id") == turn_id:
                return turn
    raise HTTPException(404, "找不到这一轮对话。")


@router.post("/api/groups/{bot_id}/{group_id}/chat")
async def chat(bot_id: str, group_id: str, request: Request):
    body = await request.json()
    text = (body.get("text") or "").strip()
    mode = (body.get("mode") or "chat").lower()
    if not text:
        raise HTTPException(400, "消息不能为空。")
    if settings.edit_password:
        provided = (request.headers.get("x-edit-password") or body.get("password") or "").strip()
        if not hmac.compare_digest(provided, settings.edit_password):
            raise HTTPException(403, "编辑口令不对。")

    target = get_app(bot_id)
    queue: asyncio.Queue = asyncio.Queue(maxsize=256)

    async def emit(ev: dict):
        try:
            queue.put_nowait(ev)
        except asyncio.QueueFull:
            # Browser is gone or too slow: drop deltas, keep terminal events.
            if ev.get("type") not in ("done", "error", "final"):
                return
            try:
                queue.get_nowait()  # free one slot
            except asyncio.QueueEmpty:
                pass
            try:
                queue.put_nowait(ev)
            except asyncio.QueueFull:
                pass

    async def run():
        try:
            await target.web_turn(group_id, text, mode, emit=emit)
        except Exception:  # noqa: BLE001
            log.exception("turn failed")
            try:
                queue.put_nowait({"type": "error", "message": "这一轮没有跑完。稍后重试；如果一直这样，请看服务日志。"})
            except asyncio.QueueFull:
                pass
        finally:
            try:
                queue.put_nowait({"type": "done"})
            except asyncio.QueueFull:
                pass

    task = asyncio.create_task(run())

    async def gen():
        try:
            yield "event: open\ndata: {}\n\n"
            while True:
                ev = await queue.get()
                yield "data: " + json.dumps(ev, ensure_ascii=False) + "\n\n"
                if ev.get("type") in ("done", "error"):
                    break
        finally:
            # Client disconnected or stream ended: stop the background turn so
            # it cannot keep writing into an unbounded queue / calling the model.
            if not task.done():
                task.cancel()

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/api/analytics/{bot_id}/{group_id}")
def analytics(bot_id: str, group_id: str):
    return get_app(bot_id).repo.analytics(group_id)


@router.get("/api/dialogue/{bot_id}/{group_id}")
def dialogue(bot_id: str, group_id: str, limit: int = 30):
    return {"entries": get_app(bot_id).repo.dialogue(group_id, limit)}


