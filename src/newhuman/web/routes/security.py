# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""Blocklist and security event routes."""
from __future__ import annotations

import time

from fastapi import APIRouter, HTTPException

from newhuman.web.state import get_app, notify

router = APIRouter()


@router.get("/api/security/{bot_id}/{group_id}")
def security_list(bot_id: str, group_id: str):
    data = get_app(bot_id).repo.security(group_id)
    now = int(__import__("time").time())
    items = []
    for item in data.get("filtered", []):
        until = int(item.get("until", 0))
        items.append({
            "sender_id": item.get("sender_id", ""),
            "level": item.get("level", "temp"),
            "until": until,
            "permanent": until > 10 ** 12,
            "expired": until <= now,
            "remaining": max(0, until - now) if until < 10 ** 12 else None,
        })
    return {
        "filtered": sorted(items, key=lambda x: x["until"], reverse=True),
        "events": data.get("events", [])[-50:],
    }


@router.post("/api/security/{bot_id}/{group_id}/block")
def security_block(bot_id: str, group_id: str, sender_id: str, hours: int = 0):
    """hours=0 means permanent until manually lifted."""
    import time as _t

    repo = get_app(bot_id).repo
    until = int(_t.time()) + hours * 3600 if hours > 0 else 10 ** 13
    level = "temp" if hours > 0 else "permanent"
    repo.set_filtered(group_id, sender_id, until, level)
    repo.add_security_event(group_id, {
        "sender_id": sender_id, "kind": "manual", "action": f"block_{level}",
        "note": f"{hours}h" if hours > 0 else "permanent",
    })
    notify(group_id)
    return {"ok": True, "until": until, "level": level}


@router.post("/api/security/{bot_id}/{group_id}/unblock")
def security_unblock(bot_id: str, group_id: str, sender_id: str):
    repo = get_app(bot_id).repo
    repo.set_filtered(group_id, sender_id, None, "cleared")
    repo.add_security_event(group_id, {
        "sender_id": sender_id, "kind": "manual", "action": "unblock", "note": "",
    })
    notify(group_id)
    return {"ok": True}


