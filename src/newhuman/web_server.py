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
from newhuman.version import AUTHOR, COPYRIGHT, LICENSE_ID, VERSION_DISPLAY, __version__

settings = Settings.from_env()
app_state = App(settings)


@asynccontextmanager
async def lifespan(_: FastAPI):
    app_state.start_background()
    app_state.repo.flush_global_stats()
    yield
    await app_state.shutdown()


_subscribers: set[asyncio.Queue] = set()


def notify(group_id: str) -> None:
    """Push a change notice to every connected browser."""
    for q in list(_subscribers):
        try:
            q.put_nowait(group_id)
        except Exception:
            _subscribers.discard(q)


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


app = FastAPI(title="NewHuman", lifespan=lifespan)
app_state.on_change = notify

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


@app.get("/api/overview")
def overview():
    repo = app_state.repo
    stats = repo.flush_global_stats()
    groups = []
    for g in repo.groups():
        counts = repo.count_messages(g["group_id"])
        groups.append({**g, **counts})
    return {
        "stats": stats,
        "groups": groups,
        "memos": len(repo.all_pending_memos()),
    }


@app.get("/api/groups")
def groups():
    return {"groups": app_state.repo.groups()}


@app.post("/api/groups/{group_id}/note")
def set_note(group_id: str, note: str = ""):
    app_state.repo.ensure_group(group_id)
    app_state.repo.set_note(group_id, note)
    notify(group_id)
    return {"ok": True}


@app.get("/api/groups/{group_id}/messages")
def messages(group_id: str, limit: int = 200):
    repo = app_state.repo
    return {
        "group": repo.group_meta(group_id),
        "records": repo.messages(group_id, limit),
    }


@app.get("/api/groups/{group_id}/turn/{turn_id}")
def turn_detail(group_id: str, turn_id: str):
    import glob

    pattern = str(app_state.repo.gdir(group_id) / "debug-*.json")
    for path in sorted(glob.glob(pattern), reverse=True):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        for turn in data.get("turns", []):
            if turn.get("id") == turn_id:
                return turn
    raise HTTPException(404, "turn not found")


@app.post("/api/groups/{group_id}/chat")
async def chat(group_id: str, request: Request):
    body = await request.json()
    text = (body.get("text") or "").strip()
    mode = (body.get("mode") or "chat").lower()
    if not text:
        raise HTTPException(400, "empty text")
    if mode == "edit" and not settings.edit_password:
        raise HTTPException(400, "edit password not configured")

    queue: asyncio.Queue = asyncio.Queue()

    async def emit(ev: dict):
        await queue.put(ev)

    async def run():
        try:
            await app_state.web_turn(group_id, text, mode, emit=emit)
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


@app.get("/api/memos")
def memos(group_id: str = ""):
    repo = app_state.repo
    items = repo.memos(group_id, "pending") if group_id else repo.all_pending_memos()
    return {
        "memos": items,
        "unread": sum(1 for m in items if not m.get("read")),
    }


@app.post("/api/memos/{group_id}/{memo_id}/read")
def memo_read(group_id: str, memo_id: str):
    app_state.repo.mark_memo_read(group_id)
    return {"ok": True}


@app.post("/api/memos/{group_id}/{memo_id}/approve")
async def memo_approve(group_id: str, memo_id: str, request: Request):
    body = await request.json()
    suggested = (body.get("suggested") or "").strip()
    if not suggested:
        raise HTTPException(400, "empty suggested text")
    memo = app_state.approve_memo(group_id, memo_id, suggested)
    if not memo:
        raise HTTPException(404, "memo not found")
    return {"ok": True, "memo": memo}


@app.post("/api/memos/{group_id}/{memo_id}/reject")
def memo_reject(group_id: str, memo_id: str):
    memo = app_state.reject_memo(group_id, memo_id)
    if not memo:
        raise HTTPException(404, "memo not found")
    return {"ok": True}


@app.get("/api/dialogue/{group_id}")
def dialogue(group_id: str, limit: int = 30):
    return {"entries": app_state.repo.dialogue(group_id, limit)}


@app.get("/api/prompts/{name}")
def get_prompt(name: str):
    from newhuman.context import MAIN_SYSTEM, POST_SYSTEM, EDIT_SYSTEM
    from newhuman.store.prompt_store import PromptStore

    defaults = {"main": MAIN_SYSTEM, "post": POST_SYSTEM, "edit": EDIT_SYSTEM}
    if name not in defaults:
        raise HTTPException(404, "unknown prompt")
    store = PromptStore(settings.prompt_dir)
    path = store.path(f"{name}.txt")
    return {"name": name, "text": store.get(f"{name}.txt", defaults[name]),
            "custom": path.exists()}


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


@app.get("/api/version")
def version():
    return {
        "version": __version__,
        "display": VERSION_DISPLAY,
        "author": AUTHOR,
        "copyright": COPYRIGHT,
        "license": LICENSE_ID,
    }


@app.get("/api/settings")
def get_settings():
    return {
        "base_url": settings.openai_base_url,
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
