# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
from __future__ import annotations

import logging

import asyncio
import hmac
import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from newhuman.app import App
from newhuman.settings import Settings
from newhuman.service_logging import setup_logging
from newhuman.infra.trace import current as trace_current, set_trace
from newhuman.providers import (
    detect_capabilities,
    load_providers,
    public_provider,
    remove_provider,
    resolve_provider,
    upsert_provider,
)
from newhuman.web.routes.ops import router as ops_router
from newhuman.web.routes.v2 import router as v2_router
from newhuman.web.state import (
    apps, get_app, notify, require_edit_password, settings, subscribers,
)
from newhuman.store.repo import (
    all_pending_memos,
    iter_bot_repos,
    load_bots,
    remove_bot,
    upsert_bot,
)

import os
import time as _time

setup_logging()
log = logging.getLogger(__name__)
_PROCESS_START = _time.time()

@asynccontextmanager
async def lifespan(_: FastAPI):
    get_app("default").start_background()
    get_app("default").repo.flush_global_stats()
    yield
    for a in apps.values():
        await a.shutdown()


app = FastAPI(title="NewHuman", lifespan=lifespan)
app.include_router(ops_router)
app.include_router(v2_router)

# Write endpoints that touch behaviour require the edit password.
# Read-only probes stay open so the UI can diagnose without a password.
_AUTH_EXEMPT = {
    "/api/settings/validate",
}

# Reads that contain group content, credentials metadata or configuration.
_SENSITIVE_PREFIXES = (
    "/api/groups", "/api/dialogue", "/api/security", "/api/analytics",
    "/api/bots", "/api/providers", "/api/settings", "/api/memos",
    "/api/config", "/api/diagnostics", "/api/logs", "/api/crashes", "/api/ops",
    "/api/prompts", "/api/models", "/api/overview", "/api/turns", "/api/v2",
)

_AUTH_FAILS: dict[str, tuple[int, float]] = {}

def _auth_allowed(ip: str, provided: str) -> tuple[bool, bool]:
    """Return (ok, rate_limited). Counts failures per client for 5 minutes."""
    now = _time.time()
    count, start = _AUTH_FAILS.get(ip, (0, now))
    if now - start > 300:
        count, start = 0, now
    if count >= 10:
        return False, True
    if hmac.compare_digest(provided or "", settings.edit_password):
        _AUTH_FAILS.pop(ip, None)
        return True, False
    _AUTH_FAILS[ip] = (count + 1, start)
    return False, False

def _problem(status: int, code: str, message: str, headers: dict | None = None) -> JSONResponse:
    return JSONResponse(
        {"detail": message, "error": {"code": code, "message": message}},
        status_code=status, media_type="application/problem+json", headers=headers or {},
    )


_CC_WINDOW = 60.0
_CC_MAX = 240
_CC_HITS: dict[str, tuple[float, int]] = {}

def _cc_allow(ip: str) -> tuple[bool, int, float]:
    """Fixed-window request limit per client. Returns ok, remaining, retry_after."""
    now = _time.time()
    start, count = _CC_HITS.get(ip, (now, 0))
    if now - start >= _CC_WINDOW:
        start, count = now, 0
    count += 1
    _CC_HITS[ip] = (start, count)
    remaining = max(0, _CC_MAX - count)
    return count <= _CC_MAX, remaining, max(0.0, _CC_WINDOW - (now - start))

@app.middleware("http")
async def _request_guard(request, call_next):
    path = request.url.path
    ip = request.client.host if request.client else "unknown"
    if path.startswith("/api"):
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > 2 * 1024 * 1024:
            return _problem(413, "payload_too_large", "请求体过大（上限 2 MiB）。")
        ok, remaining, retry = _cc_allow(ip)
        if not ok:
            return _problem(
                429, "too_many_requests", "请求过于频繁，请稍后再试。",
                headers={"Retry-After": str(int(retry) + 1),
                         "X-RateLimit-Limit": str(_CC_MAX),
                         "X-RateLimit-Remaining": "0"},
            )
    trace_id = set_trace(request.headers.get("x-trace-id", ""))
    started = _time.time()
    response = await call_next(request)
    response.headers["X-Trace-Id"] = trace_id
    if path.startswith("/api"):
        response.headers["X-RateLimit-Limit"] = str(_CC_MAX)
        response.headers["X-RateLimit-Remaining"] = str(max(0, _CC_MAX - _CC_HITS.get(ip, (0, 0))[1]))
        log.info("http_request trace_id=%s method=%s path=%s status=%s duration_ms=%.1f",
                 trace_id, request.method, path, response.status_code, (_time.time() - started) * 1000)
    return response


@app.middleware("http")
async def _security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; connect-src 'self' ws: wss:",
    )
    return response


@app.middleware("http")
async def _edit_password_guard(request, call_next):
    path = request.url.path
    write = request.method in {"POST", "PUT", "PATCH", "DELETE"}
    sensitive_read = request.method == "GET" and path.startswith(_SENSITIVE_PREFIXES)
    if (write or sensitive_read) and settings.edit_password:
        exempt = path in _AUTH_EXEMPT or path.endswith("/chat")
        if not exempt:
            provided = (request.headers.get("x-edit-password") or "").strip()
            ok, limited = _auth_allowed(request.client.host if request.client else "?", provided)
            if limited:
                return _problem(429, "too_many_requests", "尝试次数过多，5 分钟后再试。")
            if not ok:
                return _problem(403, "forbidden", "编辑口令不对。")
    return await call_next(request)

_ERROR_CODES = {
    400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found",
    409: "conflict", 413: "payload_too_large", 422: "unprocessable_entity",
    429: "too_many_requests", 500: "internal_error", 502: "bad_gateway",
    503: "service_unavailable",
}

@app.exception_handler(HTTPException)
async def _http_error(request: Request, exc: HTTPException):
    detail = exc.detail
    message = detail.get("message") if isinstance(detail, dict) else str(detail)
    payload = {
        "detail": detail,
        "error": {"code": _ERROR_CODES.get(exc.status_code, "error"), "message": message},
    }
    log.warning("http_error method=%s path=%s status=%s code=%s",
                request.method, request.url.path, exc.status_code,
                payload["error"]["code"])
    return JSONResponse(payload, status_code=exc.status_code,
                        media_type="application/problem+json")

@app.exception_handler(RequestValidationError)
async def _validation_error(request: Request, exc: RequestValidationError):
    payload = {
        "detail": exc.errors(),
        "error": {"code": "invalid_request", "message": "请求参数不合法。"},
    }
    log.warning("http_error method=%s path=%s status=422 code=invalid_request",
                request.method, request.url.path)
    return JSONResponse(payload, status_code=422,
                        media_type="application/problem+json")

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

@app.get("/demo")
def demo():
    """Read-only random-data demo; the SPA detects the pathname."""
    return FileResponse(WEB_DIR / "index.html")


@app.get("/app.js")
def app_js():
    return FileResponse(WEB_DIR / "app.js", media_type="text/javascript", headers={"Cache-Control": "no-store"})


@app.get("/styles.css")
def styles_css():
    return FileResponse(WEB_DIR / "styles.css", media_type="text/css", headers={"Cache-Control": "no-store"})


@app.websocket("/ws")
async def ws(socket: WebSocket):
    """Change notifications. The browser keeps this open and reacts to pushes."""
    await socket.accept()
    queue: asyncio.Queue = asyncio.Queue(maxsize=64)
    subscribers().add(queue)
    try:
        while True:
            try:
                group_id = await asyncio.wait_for(queue.get(), timeout=25)
                await socket.send_text(
                    json.dumps({"type": "change", "group_id": group_id}, ensure_ascii=False)
                )
            except asyncio.TimeoutError:
                await socket.send_text(json.dumps({"type": "ping"}))
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        subscribers().discard(queue)


# ---------- overview ----------

@app.get("/api/overview")
def overview():
    repos = iter_bot_repos(settings.data_root)
    groups = []
    for bot_id, repo in repos:
        for g in repo.groups():
            groups.append({**g, **repo.count_messages(g["group_id"])})
    runtime = repos[0][1].runtime() if repos else {}
    stats = get_app("default").repo.flush_global_stats()

    series: dict[str, dict] = {}
    hourly = [0] * 24
    outcomes = {"pass": 0, "replace": 0, "refuse": 0}
    by_model: dict[str, int] = {}
    latency_sum = 0.0
    latency_weight = 0
    latency_p95 = 0
    blocked = 0
    security_events = 0
    for bot_id, repo in repos:
        for gid in repo.group_ids():
            m = repo.dashboard_metrics(gid, 7)
            for row in m["series"]:
                cur = series.setdefault(row["date"], {
                    "date": row["date"], "in_count": 0, "out_count": 0,
                    "input_tokens": 0, "output_tokens": 0})
                for k in ("in_count", "out_count", "input_tokens", "output_tokens"):
                    cur[k] += int(row.get(k, 0) or 0)
            for i, n in enumerate(m["hourly"]):
                hourly[i] += int(n or 0)
            an = repo.analytics(gid)
            for k in outcomes:
                outcomes[k] += int((an.get("outcome") or {}).get(k, 0) or 0)
            for k, v in (an.get("by_model") or {}).items():
                by_model[k] = by_model.get(k, 0) + int(v or 0)
            turns = int(an.get("turns", 0) or 0)
            if turns:
                latency_sum += float((an.get("latency_ms") or {}).get("avg", 0) or 0) * turns
                latency_weight += turns
                latency_p95 = max(latency_p95, int((an.get("latency_ms") or {}).get("p95", 0) or 0))
            sec = repo.security(gid)
            blocked += len(sec.get("filtered", []))
            security_events += len(sec.get("events", []))

    from newhuman.providers import load_providers
    provider_count = len(load_providers(settings.data_root)) + 1
    dashboard = {
        "series": [series[k] for k in sorted(series)],
        "hourly": hourly,
        "outcomes": outcomes,
        "latency": {"avg": round(latency_sum / latency_weight) if latency_weight else 0,
                    "p95": latency_p95},
        "by_model": by_model,
        "blocked": blocked,
        "security_events": security_events,
        "providers": provider_count,
        "models": {
            "main": settings.main_model,
            "post": settings.post_model,
            "edit": settings.edit_model,
            "embed": settings.embed_model,
            "vision": settings.vision_model or None,
        },
        "health": {
            "api_key": bool(resolve_provider(settings.data_root, settings, "default").get("api_key")),
            "edit_password": bool(settings.edit_password),
            "bots": bool(load_bots(settings.data_root)),
            "model": bool(settings.main_model),
        },
        "process": _proc_stats(),
    }
    return {
        "stats": stats,
        "dashboard": dashboard,
        "groups": groups,
        "runtime": runtime,
        "memos": len(all_pending_memos(settings.data_root)),
        "bots": len(load_bots(settings.data_root)),
    }


def _proc_stats() -> dict:
    """Process and host metrics. Reads /proc; no extra dependency."""
    import resource
    import time as _t

    out: dict = {"uptime_seconds": int(_t.time() - _PROCESS_START)}
    try:
        with open("/proc/self/status", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    out["memory_mb"] = round(int(line.split()[1]) / 1024, 1)
                elif line.startswith("Threads:"):
                    out["threads"] = int(line.split()[1])
    except OSError:
        pass
    try:
        usage = resource.getrusage(resource.RUSAGE_SELF)
        out["cpu_seconds"] = round(usage.ru_utime + usage.ru_stime, 1)
    except Exception:
        pass
    try:
        st = os.statvfs("/")
        total = st.f_blocks * st.f_frsize
        free = st.f_bavail * st.f_frsize
        out["disk_total_gb"] = round(total / 1024 ** 3, 1)
        out["disk_used_pct"] = round((1 - free / total) * 100, 1) if total else 0
    except OSError:
        pass
    try:
        load = os.getloadavg()
        out["load"] = [round(x, 2) for x in load]
    except OSError:
        pass
    return out


@app.get("/api/logs")
def logs(unit: str = "newhuman-web", lines: int = 200, level: str = "", q: str = ""):
    """Read the systemd journal for a unit, filtered server-side."""
    import re
    import subprocess

    if unit not in ("newhuman-web", "newhuman-qq"):
        raise HTTPException(400, "只能查看 NewHuman 自己的日志。")
    cmd = ["journalctl", "-u", unit, "-n", str(max(1, min(lines, 2000))), "--no-pager",
           "-o", "short-iso"]
    try:
        raw = subprocess.run(cmd, capture_output=True, text=True, timeout=15).stdout
    except Exception as e:  # noqa: BLE001
        raise HTTPException(500, "读不到系统日志。确认服务用 systemd 启动，或直接到服务器上看 journalctl。")

    rows = []
    for line in raw.splitlines():
        if q and q.lower() not in line.lower():
            continue
        if level:
            low = line.lower()
            if level == "error" and not any(k in low for k in ("error", "fatal", "traceback", "failed")):
                continue
            if level == "warn" and not any(k in low for k in ("warn", "error", "fatal", "traceback")):
                continue
        rows.append(line)
    return {"unit": unit, "lines": rows, "count": len(rows)}


@app.get("/api/crashes")
def crashes():
    """Count abnormal exits for each NewHuman unit, from the journal."""
    import re
    import subprocess

    out: dict[str, dict] = {}
    for unit in ("newhuman-web", "newhuman-qq"):
        try:
            raw = subprocess.run(
                ["journalctl", "-u", unit, "--no-pager", "-o", "short-iso"],
                capture_output=True, text=True, timeout=15,
            ).stdout
        except Exception:
            out[unit] = {"crashes": 0, "starts": 0}
            continue
        starts = len(re.findall(r"Started NewHuman", raw))
        # one line per crash: "Failed with result 'exit-code'." — counting
        # status= as well would double every event.
        failed = len(re.findall(r"Failed with result", raw))
        out[unit] = {"crashes": failed, "starts": starts}
    return out


@app.post("/api/bots/{bot_id}/test")
async def bot_test(bot_id: str, request: Request):
    """Verify the bot credentials by requesting an access token."""
    import httpx

    body = await request.json() if await request.body() else {}
    bots_now = load_bots(settings.data_root)
    bot = next((b for b in bots_now if b["id"] == bot_id), None)
    if bot is None:
        raise HTTPException(404, "找不到这个机器人，可能已被删除。")

    app_id = (body.get("app_id") or bot.get("app_id") or "").strip()
    from newhuman.store.repo import read_bot_secret

    secret = (
        (body.get("app_secret") or "").strip()
        or read_bot_secret(settings.data_root, bot)
    )
    if not app_id or not secret:
        return {"ok": False, "error": "缺少 App ID 或 App Secret。请在机器人编辑弹窗里显式填写并保存。"}

    try:
        async with httpx.AsyncClient(timeout=12) as client:
            resp = await client.post(
                "https://bots.qq.com/app/getAppAccessToken",
                json={"appId": app_id, "clientSecret": secret},
            )
        data = resp.json()
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"没能连上 QQ 开放平台：{e}。检查服务器能否出网以及 DNS。"}

    if resp.status_code == 200 and data.get("access_token"):
        return {
            "ok": True,
            "expires_in": data.get("expires_in"),
            "message": f"凭据有效，token 有效期 {data.get('expires_in')} 秒",
        }
    return {"ok": False, "error": f"QQ 平台拒绝了这组凭据：{data.get('errmsg') or resp.status_code}。确认 App ID 和 Secret 属于同一个机器人。"}


@app.get("/api/health")
def health():
    """Liveness plus the checks that matter for a working bot."""
    from newhuman.store.repo import load_bots

    from newhuman.providers import resolve_provider
    try:
        default_provider = resolve_provider(settings.data_root, settings, "default")
    except Exception:
        default_provider = {"api_key": ""}
    checks = {
        "model_configured": bool(default_provider.get("api_key")),
        "edit_password": bool(settings.edit_password),
        "bots": len(load_bots(settings.data_root)),
        "api_key": bool(default_provider.get("api_key")),
    }
    return {"ok": checks["model_configured"] and checks["bots"] > 0,
            "checks": checks, "process": _proc_stats()}


@app.get("/api/providers")
def providers_list():
    from newhuman.providers import ensure_default_provider
    items = [public_provider(x) for x in ensure_default_provider(settings.data_root, settings)]
    return {"providers": items}

@app.post("/api/providers")
async def providers_save(request: Request):
    body = await request.json()
    if not isinstance(body, dict) or not str(body.get("id") or "").strip():
        raise HTTPException(400, "请填 Provider ID。")
    pid = str(body["id"]).strip()
    if not all(ch.isalnum() or ch in "-_" for ch in pid):
        raise HTTPException(400, "Provider ID 只能用字母、数字和 - _。")
    key = str(body.get("api_key") or "").strip()
    existing = {x.get("id"): x for x in load_providers(settings.data_root)}
    if not key and pid in existing:
        key = str(existing[pid].get("api_key") or "")
    item = {
        "id": pid,
        "name": str(body.get("name") or pid),
        "base_url": str(body.get("base_url") or "").strip(),
        "api_key": key,
        "enabled": bool(body.get("enabled", True)),
    }
    upsert_provider(settings.data_root, item)
    return {"ok": True, "provider": public_provider(item)}

@app.delete("/api/providers/{provider_id}")
def providers_delete(provider_id: str):
    if provider_id == "default":
        raise HTTPException(400, "主接口不能删除；请先指定另一个默认供应商。")
    if not remove_provider(settings.data_root, provider_id):
        raise HTTPException(404, "找不到这个 Provider。")
    return {"ok": True}

@app.get("/api/models")
async def models_list(provider: str = "default"):
    if provider == "all":
        from newhuman.providers import cached_models
        cache = cached_models(settings.data_root)
        providers = []
        for pid, item in cache.items():
            providers.append({"provider": pid, "models": [
                {"id": mid, "capabilities": detect_capabilities(mid),
                 "provider": pid} for mid in item.get("models", [])
            ], "updated_at": item.get("updated_at")})
        return {"providers": providers}
    try:
        p = resolve_provider(settings.data_root, settings, provider)
    except KeyError:
        raise HTTPException(404, "找不到这个 Provider。")
    if not p["base_url"]:
        raise HTTPException(400, "这个 Provider 没有配置接口地址。")
    from openai import AsyncOpenAI
    client = AsyncOpenAI(base_url=p["base_url"], api_key=p["api_key"])
    try:
        resp = await client.models.list()
        ids = sorted({m.id for m in resp.data if getattr(m, "id", None)})
    except Exception as exc:
        raise HTTPException(400, f"没能获取模型列表：{str(exc)[:160]}")
    return {"provider": p["id"], "models": [
        {"id": mid, "capabilities": detect_capabilities(mid)} for mid in ids
    ]}

@app.post("/api/models/refresh")
async def models_refresh():
    from newhuman.providers import refresh_all_models
    return await __import__("asyncio").to_thread(refresh_all_models, settings.data_root, settings)


@app.post("/api/health/probe")
async def health_probe():
    """Actually call the model. Proves the endpoint and key work end to end."""
    from newhuman.llm.client import LLMClient

    client = LLMClient(settings)
    try:
        res = await client.chat(
            model=settings.post_model,
            system="Reply with the single word: ok",
            user="ping",
            temperature=0,
            thinking="off",
            max_tokens=16,
        )
        content = (res.get("content") if isinstance(res, dict) else str(res)) or ""
        return {"ok": bool(content), "model": settings.post_model, "reply": content.strip()[:40]}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "model": settings.post_model, "error": str(e)[:300]}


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


@app.post("/api/bots/{bot_id}/active")
def bot_active(bot_id: str, enabled: bool = True):
    bots_now = load_bots(settings.data_root)
    for b in bots_now:
        if b["id"] == bot_id:
            b["active_message"] = enabled
            upsert_bot(settings.data_root, b)
            return {"ok": True, "active_message": enabled}
    raise HTTPException(404, "找不到这个机器人，可能已被删除。")


@app.post("/api/bots/{bot_id}/enabled")
def bot_enabled(bot_id: str, enabled: bool = True):
    bots_now = load_bots(settings.data_root)
    for b in bots_now:
        if b["id"] == bot_id:
            b["enabled"] = enabled
            upsert_bot(settings.data_root, b)
            return {"ok": True, "enabled": enabled}
    raise HTTPException(404, "找不到这个机器人，可能已被删除。")


@app.delete("/api/bots/{bot_id}")
def bot_delete(bot_id: str, purge: bool = False):
    if not remove_bot(settings.data_root, bot_id, purge_data=purge):
        raise HTTPException(404, "找不到这个机器人，可能已被删除。")
    apps.pop(bot_id, None)
    return {"ok": True, "purged": purge}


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
    raise HTTPException(404, "找不到这一轮对话。")


@app.post("/api/groups/{bot_id}/{group_id}/chat")
async def chat(bot_id: str, group_id: str, request: Request):
    body = await request.json()
    text = (body.get("text") or "").strip()
    mode = (body.get("mode") or "chat").lower()
    if not text:
        raise HTTPException(400, "消息不能为空。")
    if mode == "edit":
        if not settings.edit_password:
            raise HTTPException(400, "还没有设置编辑口令，无法改人格。在服务器的环境变量 NEWHUMAN_EDIT_PASSWORD 里设置后重启服务。")
        provided = (request.headers.get("x-edit-password") or body.get("password") or "").strip()
        if provided != settings.edit_password:
            raise HTTPException(403, "编辑口令不对，无法改人格。")

    target = get_app(bot_id)
    queue: asyncio.Queue = asyncio.Queue()

    async def emit(ev: dict):
        await queue.put(ev)

    async def run():
        try:
            await target.web_turn(group_id, text, mode, emit=emit)
        except Exception as e:  # noqa: BLE001
            log.exception("turn failed")
            await queue.put({"type": "error", "message": "这一轮没有跑完。稍后重试；如果一直这样，请看服务日志。"})
        finally:
            await queue.put({"type": "done"})

    task = asyncio.create_task(run())

    async def gen():
        yield "event: open\ndata: {}\n\n"
        while True:
            ev = await queue.get()
            yield "data: " + json.dumps(ev, ensure_ascii=False) + "\n\n"
            if ev.get("type") in ("done", "error"):
                break

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/analytics/{bot_id}/{group_id}")
def analytics(bot_id: str, group_id: str):
    return get_app(bot_id).repo.analytics(group_id)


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
        raise HTTPException(400, "这条备忘没有建议内容，无法写入人格。")
    memo = get_app(bot_id).approve_memo(group_id, memo_id, suggested)
    if not memo:
        raise HTTPException(404, "这条备忘不存在，或已经处理过了。")
    notify(group_id)
    return {"ok": True, "memo": memo}


@app.post("/api/memos/{bot_id}/{group_id}/{memo_id}/reject")
def memo_reject(bot_id: str, group_id: str, memo_id: str):
    memo = get_app(bot_id).reject_memo(group_id, memo_id)
    if not memo:
        raise HTTPException(404, "这条备忘已经处理过了。")
    return {"ok": True}


# ---------- prompts & settings ----------

@app.get("/api/prompts/{name}")
def get_prompt(name: str):
    from newhuman.context import EDIT_SYSTEM, MAIN_SYSTEM, POST_SYSTEM
    from newhuman.store.prompt_store import PromptStore

    defaults = {"main": MAIN_SYSTEM, "post": POST_SYSTEM, "edit": EDIT_SYSTEM}
    if name not in defaults:
        raise HTTPException(404, "没有这个提示词。")
    store = PromptStore(settings.prompt_dir)
    return {"name": name, "text": store.get(f"{name}.txt", defaults[name]),
            "custom": store.path(f"{name}.txt").exists()}


@app.post("/api/prompts/{name}")
async def set_prompt(name: str, request: Request):
    from newhuman.store.prompt_store import PromptStore

    if name not in ("main", "post", "edit"):
        raise HTTPException(404, "没有这个提示词。")
    require_edit_password(request)
    body = await request.json()
    text = (body.get("text") or "").strip()
    if not text:
        raise HTTPException(400, "提示词不能为空。")
    PromptStore(settings.prompt_dir).set(f"{name}.txt", text)
    return {"ok": True}


@app.post("/api/prompts/{name}/reset")
def reset_prompt(name: str, request: Request):
    from newhuman.store.prompt_store import PromptStore

    if name not in ("main", "post", "edit"):
        raise HTTPException(404, "没有这个提示词。")
    require_edit_password(request)
    PromptStore(settings.prompt_dir).reset(f"{name}.txt")
    return {"ok": True}


FIELD_LABEL = {
    "max_tokens_main": "主对话最大输出", "max_tokens_post": "后处理最大输出",
    "main_model": "主对话模型", "post_model": "后处理模型", "edit_model": "改人格模型",
    "debounce": "消息合并等待", "embed_model": "记忆向量模型", "memory_mode": "记忆模式",
}


@app.post("/api/settings")
async def update_settings(request: Request):
    """Persist runtime-tunable values. Keys outside the whitelist are ignored."""
    from newhuman.settings import WRITABLE

    body = await request.json()
    if not isinstance(body, dict):
        raise HTTPException(400, "请求格式不对，需要传一个 JSON 对象。")
    from newhuman.settings import FIELDS

    values = {k: v for k, v in body.items() if k in WRITABLE}
    ignored = sorted(k for k in body if k not in WRITABLE)
    if not values:
        raise HTTPException(400, "没有可保存的字段。")

    errors: dict[str, str] = {}
    for key, raw in list(values.items()):
        meta = FIELDS.get(key, {})
        label = meta.get("label", key)
        unit = meta.get("unit")
        suffix = f"（{unit}）" if unit else ""
        allowed = meta.get("enum")
        if allowed:
            low = str(raw).strip().lower()
            if low not in allowed:
                errors[key] = f"「{label}」只能是 {' / '.join(allowed)}。"
                continue
            values[key] = low
            continue
        if meta.get("type") == "bool":
            continue
        if meta.get("type") in {"int", "float"}:
            try:
                num: float | int = float(raw) if meta.get("type") == "float" else int(float(raw))
            except (TypeError, ValueError):
                errors[key] = f"「{label}」要填数字{suffix}。"
                continue
            lo, hi = meta.get("min"), meta.get("max")
            if lo is not None and num < lo:
                errors[key] = f"「{label}」不能小于 {lo}{suffix}。"
                continue
            if hi is not None and num > hi:
                errors[key] = f"「{label}」不能大于 {hi}{suffix}。"
                continue
            values[key] = num
        else:
            values[key] = "" if raw is None else str(raw).strip()
    if errors:
        raise HTTPException(400, {"errors": errors})
    from newhuman.providers import load_providers
    provider_ids = {"default", ""} | {p.get("id") for p in load_providers(settings.data_root)}
    for key, value in list(values.items()):
        if key.endswith("_provider") and value not in provider_ids:
            ignored = sorted(set(ignored) | {key})
            values.pop(key, None)
    written = settings.write_overrides(values)
    from newhuman.settings import RESTART_REQUIRED, append_audit
    changed = {}
    for key, value in written.items():
        if "key" in key or "password" in key or "api_key" in key:
            changed[key] = "已变更"
        else:
            changed[key] = value
    append_audit(settings.data_root, {"source": "web", "action": "settings.update", "fields": changed})
    return {
        "ok": True,
        "written": written,
        "ignored": ignored,
        "restart_required": sorted(set(written) & RESTART_REQUIRED),
    }



@app.post("/api/settings/password")
def set_password(password: str = ""):
    """Edit password is deliberately env-only; report where to set it."""
    raise HTTPException(
        400,
        "编辑口令只能通过环境变量 NEWHUMAN_EDIT_PASSWORD 设置，改后重启服务。",
    )


@app.post("/api/memory/probe")
async def memory_probe():
    """Check whether the configured embedding model actually answers."""
    from newhuman.llm.client import LLMClient

    client = LLMClient(settings)
    vec = await client.embed("ping")
    if vec is None:
        return {"ok": False, "model": settings.embed_model,
                "error": "没有可用的向量模型，已改用最近几条消息做记忆。"}
    # 真正跑一次检索，而不是只 ping 一次 embedding
    indexed = 0
    hits = 0
    try:
        from newhuman.store.repo import iter_bot_repos
        from newhuman.store.vectors import VectorStore
        for _bid, repo in iter_bot_repos(settings.data_root):
            for g in repo.groups():
                store = VectorStore(repo.gdir(g.get("group_id", "")))
                n = len(store._load().get("items") or [])
                indexed += n
                if n and not hits:
                    hits = len(store.search(vec, k=3, min_score=0.0))
    except Exception as exc:
        return {"ok": False, "model": settings.embed_model, "dim": len(vec),
                "error": f"检索失败：{exc}"}
    return {"ok": True, "model": settings.embed_model, "dim": len(vec),
            "indexed": indexed, "retrievable": hits}


@app.get("/api/profiles")
def profiles_list():
    data = settings.load_profiles()
    return {"active": data.get("active", "default"),
            "profiles": [{"id": k, **v} for k, v in data.get("profiles", {}).items()]}

@app.post("/api/profiles")
async def profiles_save(request: Request):
    from newhuman.settings import WRITABLE
    body = await request.json()
    pid = str(body.get("id") or "").strip()
    if not pid or not all(c.isalnum() or c in "-_" for c in pid):
        raise HTTPException(400, "方案 ID 只能用字母、数字、- _。")
    values = {k: v for k, v in body.items() if k not in {"id"}}
    if not any(k in WRITABLE for k in values):
        values = {k: getattr(settings, k) for k in WRITABLE if hasattr(settings, k)}
    data = settings.load_profiles()
    data["profiles"][pid] = values
    settings.save_profiles(data)
    return {"ok": True, "id": pid}

@app.post("/api/profiles/{pid}/activate")
def profiles_activate(pid: str):
    try:
        return {"ok": True, "profile": settings.apply_profile(pid)}
    except KeyError:
        raise HTTPException(404, "找不到这个方案。")

@app.delete("/api/profiles/{pid}")
def profiles_delete(pid: str):
    data = settings.load_profiles()
    if pid == "default" or pid not in data["profiles"]:
        raise HTTPException(400, "默认方案不能删除，或方案不存在。")
    data["profiles"].pop(pid, None)
    if data.get("active") == pid:
        data["active"] = "default"
    settings.save_profiles(data)
    return {"ok": True}

@app.get("/api/settings")
def get_settings():
    from newhuman.settings import FIELDS, RESTART_REQUIRED as RESTART_FIELDS

    stored = settings.overrides()
    fields = []
    for key, meta in FIELDS.items():
        value = settings.openai_base_url if key == "openai_base_url" else getattr(settings, key, None)
        env_name = meta.get("env", "")
        source = "override" if key in stored else ("env" if env_name and os.getenv(env_name) else "default")
        unit = meta.get("unit")
        fields.append({
            "key": key, "label": meta.get("label", key), "unit": unit,
            "type": "enum" if meta.get("enum") else meta.get("type", "str"),
            "options": meta.get("enum"),
            "label_key": f"settings.field.{key}.label",
            "help": meta.get("help", ""), "help_key": f"settings.field.{key}.help" if meta.get("help") else None,
            "unit_key": {"秒": "unit.seconds", "条": "unit.messages", "Token": "unit.tokens"}.get(unit or ""),
            "group": meta.get("group", "other"),
            "enum": meta.get("enum"), "min": meta.get("min"), "max": meta.get("max"),
            "value": value, "source": source, "restart": key in RESTART_FIELDS,
        })
    return {
        "fields": fields,
        "overrides": sorted(stored),
        "has_password": bool(settings.edit_password),
        "has_api_key": bool(resolve_provider(settings.data_root, settings, "default").get("api_key")),
    }


@app.delete("/api/settings/{key}")
def delete_setting(key: str):
    from newhuman.settings import FIELDS
    if key not in FIELDS:
        raise HTTPException(404, "没有这个设置项。")
    settings.clear_overrides([key])
    fresh = type(settings).from_env()
    if hasattr(fresh, key):
        setattr(settings, key, getattr(fresh, key))
    return {"ok": True, "cleared": key}


@app.post("/api/settings/reset")
def reset_settings():
    from newhuman.settings import FIELDS, RESTART_REQUIRED as RESTART_FIELDS
    settings.clear_overrides(None)
    fresh = type(settings).from_env()
    for key in FIELDS:
        if hasattr(fresh, key):
            setattr(settings, key, getattr(fresh, key))
    return {"ok": True, "restart_required": sorted(RESTART_FIELDS)}


@app.post("/api/memory/rebuild")
async def memory_rebuild(bot_id: str = "", group_id: str = "", limit: int = 200):
    """Re-embed historical messages so recall works for old conversations."""
    from newhuman.llm.client import LLMClient
    from newhuman.store.repo import iter_bot_repos
    from newhuman.store.vectors import VectorStore

    client = LLMClient(settings)
    indexed = 0
    failed = 0
    for bid, repo in iter_bot_repos(settings.data_root):
        if bot_id and bid != bot_id:
            continue
        for g in repo.groups():
            gid = g.get("group_id", "")
            if group_id and gid != group_id:
                continue
            store = VectorStore(repo.gdir(gid), gid)
            for rec in repo.messages(gid, limit):
                text = (rec.get("post_text") or rec.get("raw_text") or rec.get("text") or "").strip()
                if not text:
                    continue
                kind = "published" if rec.get("direction") == "out" else "chat"
                try:
                    vec = await client.embed(text)
                except Exception:
                    vec = None
                if not vec:
                    failed += 1
                    continue
                store.upsert(rec.get("id", ""), int(rec.get("ts") or 0), text,
                             vec, settings.embed_model, kind)
                indexed += 1
    return {"ok": True, "indexed": indexed, "failed": failed,
            "model": settings.embed_model}


# ---------- validation, probes, audit, diagnostics, ops ----------

@app.post("/api/settings/validate")
async def validate_settings(request: Request):
    """Check values without writing. Same rules as the real save."""
    from newhuman.settings import FIELDS, WRITABLE
    from newhuman.providers import load_providers

    body = await request.json()
    if not isinstance(body, dict):
        raise HTTPException(400, "请求格式不对，需要传一个 JSON 对象。")
    errors: dict[str, str] = {}
    unknown = sorted(k for k in body if k not in FIELDS)
    for key, raw in body.items():
        meta = FIELDS.get(key)
        if not meta:
            continue
        label = meta.get("label", key)
        allowed = meta.get("enum")
        if allowed and str(raw).strip().lower() not in allowed:
            errors[key] = f"「{label}」只能是 {' / '.join(allowed)}。"
            continue
        if meta.get("type") == "bool":
            continue
        if meta.get("type") in {"int", "float"}:
            try:
                num = float(raw)
            except (TypeError, ValueError):
                errors[key] = f"「{label}」要填数字。"
                continue
            lo, hi = meta.get("min"), meta.get("max")
            if lo is not None and num < lo:
                errors[key] = f"「{label}」不能小于 {lo}。"
            if hi is not None and num > hi:
                errors[key] = f"「{label}」不能大于 {hi}。"
        if key.endswith("_provider") and raw not in ("", None, "default"):
            if raw not in {p.get("id") for p in load_providers(settings.data_root)}:
                errors[key] = f"「{label}」指向的供应商不存在。"
    return {"ok": not errors, "errors": errors, "unknown": unknown,
            "writable": sorted(WRITABLE)}


@app.post("/api/providers/{provider_id}/probe")
async def provider_probe(provider_id: str):
    """Verify the provider key, list models, and report capabilities."""
    from newhuman.providers import resolve_provider, detect_capabilities

    try:
        p = resolve_provider(settings.data_root, settings, provider_id)
    except KeyError:
        raise HTTPException(404, "找不到这个 Provider。")
    if not p["base_url"]:
        raise HTTPException(400, "这个供应商没有配置接口地址。")
    from openai import AsyncOpenAI
    client = AsyncOpenAI(base_url=p["base_url"], api_key=p["api_key"])
    try:
        resp = await client.models.list()
        ids = sorted({m.id for m in resp.data if getattr(m, "id", None)})
    except Exception as exc:
        return {"ok": False, "provider": p["id"],
                "error": f"没能连上供应商：{str(exc)[:160]}"}
    sample = ids[:5]
    caps = {mid: detect_capabilities(mid) for mid in sample}
    return {"ok": True, "provider": p["id"], "model_count": len(ids),
            "models": sample, "capabilities": caps}


@app.get("/api/settings/audit")
def settings_audit(limit: int = 60):
    from pathlib import Path
    path = Path(settings.data_root) / "settings-audit.jsonl"
    if not path.exists():
        return {"events": []}
    lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()[-limit:]
    out = []
    for line in reversed(lines):
        try:
            out.append(json.loads(line))
        except Exception:
            continue
    return {"events": out}


@app.get("/api/config/export")
def config_export():
    """Snapshot of settings/providers/prompts with secrets redacted."""
    from pathlib import Path
    from newhuman.providers import load_providers, public_provider
    from newhuman.store.prompt_store import PromptStore

    from newhuman.context import EDIT_SYSTEM, MAIN_SYSTEM, POST_SYSTEM
    defaults = {"main": MAIN_SYSTEM, "post": POST_SYSTEM, "edit": EDIT_SYSTEM}
    store = PromptStore(settings.prompt_dir)
    prompts = {}
    for name in ("main", "post", "edit"):
        prompts[name] = store.get(f"{name}.txt", defaults[name])
    from newhuman.providers import ensure_default_provider
    return {
        "version": 1,
        "settings": settings.overrides(),
        "providers": [public_provider(p) for p in ensure_default_provider(settings.data_root, settings)],
        "prompts": prompts,
        "bots": [
            {k: v for k, v in b.items() if k != "app_secret"}
            for b in load_bots(settings.data_root)
        ],
    }


@app.post("/api/config/import")
async def config_import(request: Request):
    """Apply an exported snapshot. Secrets are never imported."""
    from newhuman.providers import upsert_provider, load_providers
    from newhuman.store.prompt_store import PromptStore
    from newhuman.settings import FIELDS, append_audit

    body = await request.json()
    if not isinstance(body, dict):
        raise HTTPException(400, "导入内容格式不对。")
    applied: dict[str, int] = {}

    incoming_settings = body.get("settings")
    if isinstance(incoming_settings, dict):
        clean = {k: v for k, v in incoming_settings.items() if k in FIELDS and k in __import__("newhuman.settings", fromlist=["WRITABLE"]).WRITABLE}
        settings.write_overrides(clean)
        applied["settings"] = len(clean)

    incoming_prompts = body.get("prompts")
    if isinstance(incoming_prompts, dict):
        store = PromptStore(settings.prompt_dir)
        n = 0
        for name in ("main", "post", "edit"):
            text = incoming_prompts.get(name)
            if isinstance(text, str) and text.strip():
                store.set(f"{name}.txt", text)
                n += 1
        applied["prompts"] = n

    incoming_providers = body.get("providers")
    if isinstance(incoming_providers, list):
        existing = {p.get("id") for p in load_providers(settings.data_root)}
        n = 0
        for item in incoming_providers:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            if item["id"] in existing:
                continue  # never overwrite credentials silently
            upsert_provider(settings.data_root, {
                "id": item["id"], "name": item.get("name") or item["id"],
                "base_url": item.get("base_url") or "",
                "enabled": bool(item.get("enabled", True)),
            })
            n += 1
        applied["providers"] = n

    append_audit(settings.data_root, {"source": "web", "action": "config.import", "fields": applied})
    return {"ok": True, "applied": applied}
