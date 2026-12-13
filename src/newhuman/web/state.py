# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""Shared runtime state for the HTTP layer.

Routes import from here so they never import the application module itself.
"""
from __future__ import annotations

import asyncio
import hmac
import threading
from typing import Any

from fastapi import HTTPException, Request

from newhuman.app import App
from newhuman.settings import Settings

settings = Settings.from_env()
apps: dict[str, App] = {}
_apps_lock = threading.Lock()


def get_app(bot_id: str) -> App:
    """One App per bot, created on first use (thread-safe double-check)."""
    app = apps.get(bot_id)
    if app is not None:
        return app
    with _apps_lock:
        app = apps.get(bot_id)
        if app is None:
            app = App(settings, bot_id=bot_id)
            apps[bot_id] = app
        return app


_subscribers: set[asyncio.Queue] = set()
_loop: asyncio.AbstractEventLoop | None = None


def bind_loop(loop: asyncio.AbstractEventLoop) -> None:
    """Remember the server loop so sync routes can schedule notifications."""
    global _loop
    _loop = loop


def notify(group_id: str) -> None:
    """Push a change notice to every connected browser.

    Sync routes run in a thread-pool worker; asyncio.Queue is not thread-safe,
    so marshal the put back onto the server loop when one is bound.
    """
    for q in list(_subscribers):
        try:
            if _loop is not None:
                _loop.call_soon_threadsafe(_put, q, group_id)
            else:
                q.put_nowait(group_id)
        except Exception:
            _subscribers.discard(q)


def _put(q: asyncio.Queue, group_id: str) -> None:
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
