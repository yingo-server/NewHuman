# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse

from newhuman.app import App
from newhuman.settings import Settings
from newhuman.store.repo import (
    all_pending_memos,
    iter_bot_repos,
    load_bots,
    remove_bot,
    upsert_bot,
)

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


@asynccontextmanager
async def lifespan(_: FastAPI):
    get_app("default").start_background()
    get_app("default").repo.flush_global_stats()
    yield
    for a in apps.values():
        await a.shutdown()


app = FastAPI(title="NewHuman", lifespan=lifespan)
get_app("default").on_change = notify


def _find_web_dir() -> Path:
    """Locate the prebuilt bundle. Built by CI, fetched by install.sh."""
    root = Path(__file__).resolve().parents[2]
    for candidate in (root / "web-src" / "dist", root / "web"):
        if (candidate / "index.html").exists():
            return candidate
    return root / "web-src" / "dist"


WEB_DIR = _find_web_dir()


@app.get("/")
def index():
    return FileResponse(WEB_DIR / "index.html")


@app.get("/app.js")
def app_js():
    return FileResponse(WEB_DIR / "app.js", media_type="text/javascript")


@app.get("/styles.css")
def styles_css():
    return FileResponse(WEB_DIR / "styles.css", media_type="text/css")


@app.get("/api/events")
async def events(request: Request):
    queue: asyncio.Queue = asyncio.Queue(maxsize=64)
    _subscribers.add(queue)

    async def gen():
        try:
            yield "retry: 3000\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    group_id = await asyncio.wait_for(queue.get(), timeout=20)
                    payload = json.dumps({"group_id": group_id}, ensure_ascii=False)
                    yield f"event: change\ndata: {payload}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            _subscribers.discard(queue)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ---------- overview ----------

@app.get("/api/overview")
def overview():
    repos = iter_bot_repos(settings.data_root)
    groups = []
    for bot_id, repo in repos:
        for g in repo.groups():
            groups.append({**g, **repo.count_messages(g["group_id"])})
    runtime = repos[0][1].runtime() if repos else {}
    return {
        "stats": get_app("default").repo.flush_global_stats(),
        "groups": groups,
        "runtime": runtime,
        "memos": len(all_pending_memos(settings.data_root)),
        "bots": len(load_bots(settings.data_root)),
    }


@app.get("/api/health")
def health():
    """Liveness plus the checks that matter for a working bot."""
    from newhuman.store.repo import load_bots

    checks = {
        "model_configured": bool(settings.openai_api_key),
        "edit_password": bool(settings.edit_password),
        "bots": len(load_bots(settings.data_root)),
    }
    return {"ok": checks["model_configured"] and checks["bots"] > 0, "checks": checks}


@app.get("/api/version")
def version():
    from newhuman.version import AUTHOR, COPYRIGHT, LICENSE_ID, VERSION_DISPLAY, __version__

    return {
        "version": __version__,
        "display": VERSION_DISPLAY,
        "author": AUTHOR,
        "copyright": COPYRIGHT,
        "license": LICENSE_ID,
    }


# ---------- bots ----------

@app.get("/api/bots")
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


@app.post("/api/bots")
async def bot_upsert(request: Request):
    body = await request.json()
    bot_id = (body.get("id") or "").strip()
    if not bot_id:
        raise HTTPException(400, "id is required")
    if not all(c.isalnum() or c in "-_" for c in bot_id):
        raise HTTPException(400, "id may only contain letters, digits, - and _")
    bot = {
        "id": bot_id,
        "name": (body.get("name") or bot_id).strip(),
        "protocol": body.get("protocol") or "qq_official",
        "app_id": (body.get("app_id") or "").strip(),
        "secret_env": (body.get("secret_env") or f"QQ_APP_SECRET_{bot_id.upper()}").strip(),
        "active_message": bool(body.get("active_message")),
        "enabled": bool(body.get("enabled", True)),
    }
    upsert_bot(settings.data_root, bot)
    return {"ok": True, "bot": bot}


@app.post("/api/bots/{bot_id}/active")
def bot_active(bot_id: str, enabled: bool = True):
    bots_now = load_bots(settings.data_root)
    for b in bots_now:
        if b["id"] == bot_id:
            b["active_message"] = enabled
            upsert_bot(settings.data_root, b)
            return {"ok": True, "active_message": enabled}
    raise HTTPException(404, "bot not found")


@app.post("/api/bots/{bot_id}/enabled")
def bot_enabled(bot_id: str, enabled: bool = True):
    bots_now = load_bots(settings.data_root)
    for b in bots_now:
        if b["id"] == bot_id:
            b["enabled"] = enabled
            upsert_bot(settings.data_root, b)
            return {"ok": True, "enabled": enabled}
    raise HTTPException(404, "bot not found")


@app.delete("/api/bots/{bot_id}")
def bot_delete(bot_id: str):
    if not remove_bot(settings.data_root, bot_id):
        raise HTTPException(404, "bot not found")
    apps.pop(bot_id, None)
    return {"ok": True}


# ---------- groups ----------

@app.get("/api/groups")
def groups():
    out = []
    for bot_id, repo in iter_bot_repos(settings.data_root):
        for g in repo.groups():
            out.append({**g, "bot_id": bot_id, **repo.count_messages(g["group_id"])})
    return {"groups": out}


@app.post("/api/groups/{bot_id}/{group_id}/note")
def set_note(bot_id: str, group_id: str, note: str = ""):
    repo = get_app(bot_id).repo
    repo.ensure_group(group_id)
    repo.set_note(group_id, note)
    notify(group_id)
    return {"ok": True}


@app.get("/api/groups/{bot_id}/{group_id}/messages")
def messages(bot_id: str, group_id: str, limit: int = 200):
    repo = get_app(bot_id).repo
    return {"group": repo.group_meta(group_id), "records": repo.messages(group_id, limit)}


@app.get("/api/groups/{bot_id}/{group_id}/turn/{turn_id}")
def turn_detail(bot_id: str, group_id: str, turn_id: str):
    import glob

    repo = get_app(bot_id).repo
    for path in sorted(glob.glob(str(repo.gdir(group_id) / "debug-*.json")), reverse=True):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        for turn in data.get("turns", []):
            if turn.get("id") == turn_id:
                return turn
    raise HTTPException(404, "turn not found")


@app.post("/api/groups/{bot_id}/{group_id}/chat")
async def chat(bot_id: str, group_id: str, request: Request):
    body = await request.json()
    text = (body.get("text") or "").strip()
    mode = (body.get("mode") or "chat").lower()
    if not text:
        raise HTTPException(400, "empty text")
    if mode == "edit" and not settings.edit_password:
        raise HTTPException(400, "edit password not configured")

    target = get_app(bot_id)
    queue: asyncio.Queue = asyncio.Queue()

    async def emit(ev: dict):
        await queue.put(ev)

    async def run():
        try:
            await target.web_turn(group_id, text, mode, emit=emit)
        except Exception as e:  # noqa: BLE001
            await queue.put({"type": "error", "message": str(e)[:200]})
        finally:
            await queue.put({"type": "done"})

    async def wrapped():
        try:
            await run()
        finally:
            notify(group_id)

    task = asyncio.create_task(wrapped())

    async def gen():
        yield "event: open\ndata: {}\n\n"
        while True:
            ev = await queue.get()
            yield "data: " + json.dumps(ev, ensure_ascii=False) + "\n\n"
            if ev.get("type") in ("done", "error"):
                break

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/dialogue/{bot_id}/{group_id}")
def dialogue(bot_id: str, group_id: str, limit: int = 30):
    return {"entries": get_app(bot_id).repo.dialogue(group_id, limit)}


# ---------- security / blocklist ----------

@app.get("/api/security/{bot_id}/{group_id}")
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


@app.post("/api/security/{bot_id}/{group_id}/block")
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


@app.post("/api/security/{bot_id}/{group_id}/unblock")
def security_unblock(bot_id: str, group_id: str, sender_id: str):
    repo = get_app(bot_id).repo
    repo.set_filtered(group_id, sender_id, None, "cleared")
    repo.add_security_event(group_id, {
        "sender_id": sender_id, "kind": "manual", "action": "unblock", "note": "",
    })
    notify(group_id)
    return {"ok": True}


# ---------- memos ----------

@app.get("/api/memos")
def memos():
    items = all_pending_memos(settings.data_root)
    return {"memos": items, "unread": sum(1 for m in items if not m.get("read"))}


@app.post("/api/memos/{bot_id}/{group_id}/{memo_id}/read")
def memo_read(bot_id: str, group_id: str, memo_id: str):
    get_app(bot_id).repo.mark_memo_read(group_id)
    return {"ok": True}


@app.post("/api/memos/{bot_id}/{group_id}/{memo_id}/approve")
async def memo_approve(bot_id: str, group_id: str, memo_id: str, request: Request):
    body = await request.json()
    suggested = (body.get("suggested") or "").strip()
    if not suggested:
        raise HTTPException(400, "empty suggested text")
    memo = get_app(bot_id).approve_memo(group_id, memo_id, suggested)
    if not memo:
        raise HTTPException(404, "memo not found")
    notify(group_id)
    return {"ok": True, "memo": memo}


@app.post("/api/memos/{bot_id}/{group_id}/{memo_id}/reject")
def memo_reject(bot_id: str, group_id: str, memo_id: str):
    memo = get_app(bot_id).reject_memo(group_id, memo_id)
    if not memo:
        raise HTTPException(404, "memo not found")
    return {"ok": True}


# ---------- prompts & settings ----------

@app.get("/api/prompts/{name}")
def get_prompt(name: str):
    from newhuman.context import EDIT_SYSTEM, MAIN_SYSTEM, POST_SYSTEM
    from newhuman.store.prompt_store import PromptStore

    defaults = {"main": MAIN_SYSTEM, "post": POST_SYSTEM, "edit": EDIT_SYSTEM}
    if name not in defaults:
        raise HTTPException(404, "unknown prompt")
    store = PromptStore(settings.prompt_dir)
    return {"name": name, "text": store.get(f"{name}.txt", defaults[name]),
            "custom": store.path(f"{name}.txt").exists()}


@app.post("/api/prompts/{name}")
async def set_prompt(name: str, request: Request):
    from newhuman.store.prompt_store import PromptStore

    if name not in ("main", "post", "edit"):
        raise HTTPException(404, "unknown prompt")
    body = await request.json()
    text = (body.get("text") or "").strip()
    if not text:
        raise HTTPException(400, "empty prompt")
    PromptStore(settings.prompt_dir).set(f"{name}.txt", text)
    return {"ok": True}


@app.post("/api/prompts/{name}/reset")
def reset_prompt(name: str):
    from newhuman.store.prompt_store import PromptStore

    if name not in ("main", "post", "edit"):
        raise HTTPException(404, "unknown prompt")
    PromptStore(settings.prompt_dir).reset(f"{name}.txt")
    return {"ok": True}


@app.get("/api/settings")
def get_settings():
    return {
        "base_url": settings.openai_base_url,
        "has_password": bool(settings.edit_password),
        "main_model": settings.main_model,
        "post_model": settings.post_model,
        "edit_model": settings.edit_model,
        "thinking": {"main": settings.thinking_main, "post": settings.thinking_post,
                     "edit": settings.thinking_edit},
        "max_tokens": {"main": settings.max_tokens_main, "post": settings.max_tokens_post,
                       "edit": settings.max_tokens_edit},
        "debounce": settings.debounce_seconds,
        "rate": {"user_window": settings.rate_user_window,
                 "user_limit": settings.rate_user_limit,
                 "user_minute": settings.rate_user_minute,
                 "group_minute": settings.rate_group_minute},
    }
