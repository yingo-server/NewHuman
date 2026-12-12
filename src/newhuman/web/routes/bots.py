# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""Bot registry routes. Credentials are written to per-bot files, never JSON."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from newhuman.store.repo import (
    iter_bot_repos, load_bots, remove_bot, upsert_bot, write_bot_secret,
)
from newhuman.web.state import apps, settings

router = APIRouter()


@router.get("/api/bots")
def bots():
    items = load_bots(settings.data_root)
    for b in items:
        b.pop("app_secret", None)
        repo_ids = {rid for rid, _ in iter_bot_repos(settings.data_root)}
        b["groups"] = (
            sum(1 for gid in __import__("newhuman.store.repo", fromlist=["Repo"]).Repo(
                settings.data_root, b["id"]).group_ids())
            if b["id"] in repo_ids else 0
        )
    return {"bots": items}


@router.post("/api/bots")
async def bot_upsert(request: Request):
    body = await request.json()
    bot_id = (body.get("id") or "").strip()
    if not bot_id:
        raise HTTPException(400, "请填机器人 ID。")
    if not all(c.isalnum() or c in "-_" for c in bot_id):
        raise HTTPException(400, "机器人 ID 只能用字母、数字和 - _，例如 bot_1。")
    # merge over any existing entry so an edit cannot silently reset fields
    existing = dict(next((b for b in load_bots(settings.data_root) if b["id"] == bot_id), {}))
    existing.pop("secret_env", None)
    bot = {
        "id": bot_id,
        "name": (body.get("name") or existing.get("name") or bot_id).strip(),
        "protocol": body.get("protocol") or existing.get("protocol") or "qq_official",
        "app_id": (body.get("app_id") or existing.get("app_id") or "").strip(),
        "active_message": bool(body.get("active_message", existing.get("active_message", False))),
        "all_group_messages": bool(body.get("all_group_messages", existing.get("all_group_messages", False))),
        "group_admin": bool(body.get("group_admin", existing.get("group_admin", False))),
        "enabled": bool(body.get("enabled", existing.get("enabled", True))),
    }
    from newhuman.store.repo import write_bot_secret

    secret = (body.get("app_secret") or "").strip()
    if secret:
        write_bot_secret(settings.data_root, bot_id, secret)
        bot["has_secret"] = True
    upsert_bot(settings.data_root, bot)
    return {"ok": True, "bot": bot}


@router.post("/api/bots/{bot_id}/active")
def bot_active(bot_id: str, enabled: bool = True):
    bots_now = load_bots(settings.data_root)
    for b in bots_now:
        if b["id"] == bot_id:
            b["active_message"] = enabled
            upsert_bot(settings.data_root, b)
            return {"ok": True, "active_message": enabled}
    raise HTTPException(404, "找不到这个机器人，可能已被删除。")


@router.post("/api/bots/{bot_id}/enabled")
def bot_enabled(bot_id: str, enabled: bool = True):
    bots_now = load_bots(settings.data_root)
    for b in bots_now:
        if b["id"] == bot_id:
            b["enabled"] = enabled
            upsert_bot(settings.data_root, b)
            return {"ok": True, "enabled": enabled}
    raise HTTPException(404, "找不到这个机器人，可能已被删除。")


@router.delete("/api/bots/{bot_id}")
def bot_delete(bot_id: str, purge: bool = False):
    if not remove_bot(settings.data_root, bot_id, purge_data=purge):
        raise HTTPException(404, "找不到这个机器人，可能已被删除。")
    apps.pop(bot_id, None)
    return {"ok": True, "purged": purge}


