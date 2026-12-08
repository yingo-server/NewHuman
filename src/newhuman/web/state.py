# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""Shared runtime state for the HTTP layer.

Routes import from here so they never import the application module itself.
"""
from __future__ import annotations

import asyncio
import hmac
from typing import Any

from fastapi import HTTPException, Request

from newhuman.app import App
from newhuman.settings import Settings

settings = Settings.from_env()
apps: dict[str, App] = {}


def get_app(bot_id: str) -> App:
    """One App per bot, created on first use."""
    if bot_id not in apps:
        apps[bot_id] = App(settings, bot_id=bot_id)
    return apps[bot_id]


_subscribers: set[asyncio.Queue] = set()


def notify(group_id: str) -> None:
    """Push a change notice to every connected browser."""
    for q in list(_subscribers):
        try:
            q.put_nowait(group_id)
        except Exception:
            _subscribers.discard(q)


def subscribers() -> set[asyncio.Queue]:
    return _subscribers


def require_edit_password(request: Request) -> None:
    """Guard writes that can change bot behaviour."""
    if not settings.edit_password:
        return
    provided = (request.headers.get("x-edit-password") or "").strip()
    if not hmac.compare_digest(provided, settings.edit_password):
        raise HTTPException(403, "编辑口令不对。")
