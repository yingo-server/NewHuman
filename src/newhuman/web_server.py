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
from newhuman.web.routes.bots import router as bots_router
from newhuman.web.routes.memos import router as memos_router
from newhuman.web.routes.providers import router as providers_router
from newhuman.web.routes.settings import router as settings_router
from newhuman.web.routes.security import router as security_router
from newhuman.web.routes.groups import router as groups_router
from newhuman.web.routes.ops import router as ops_router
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
    from newhuman.web.state import bind_loop
    bind_loop(asyncio.get_running_loop())
    get_app("default").start_background()
    get_app("default").repo.flush_global_stats()
    yield
    for a in apps.values():
        await a.shutdown()


app = FastAPI(title="NewHuman", lifespan=lifespan)
app.include_router(ops_router)
app.include_router(groups_router)
app.include_router(bots_router)
app.include_router(memos_router)
app.include_router(providers_router)
app.include_router(settings_router)
app.include_router(security_router)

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
    "/api/prompts", "/api/models", "/api/model-registry", "/api/overview", "/api/turns",
)

_AUTH_FAILS: dict[str, tuple[int, float]] = {}

_LOOPBACK = {"127.0.0.1", "::1", "localhost"}

def _auth_allowed(ip: str, provided: str) -> tuple[bool, bool]:
    """Return (ok, rate_limited). Counts failures per client for 5 minutes."""
    now = _time.time()
    _sweep(_AUTH_FAILS, 300, now, 1)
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

def _sweep(store: dict, ttl: float, now: float, ts_index: int) -> None:
    """Drop entries whose timestamp is older than ttl to bound memory."""
    if len(store) <= 512:
        return
    for k, v in list(store.items()):
        try:
            ts = float(v[ts_index])
        except (TypeError, ValueError, IndexError):
            ts = 0.0
        if now - ts > ttl:
            store.pop(k, None)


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
    _sweep(_CC_HITS, _CC_WINDOW, now, 0)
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
    elif (write or sensitive_read) and not settings.edit_password:
        # No password configured: restrict state-changing calls and sensitive
        # reads to loopback so a default install bound to 0.0.0.0 is not wide
        # open. Ordinary public reads stay available.
        if path not in _AUTH_EXEMPT and not path.endswith("/chat"):
            host = request.client.host if request.client else "?"
            if host not in _LOOPBACK:
                return _problem(
                    403, "forbidden",
                    "未设置编辑口令，已拒绝来自非本机的写入或敏感读取。请在服务器设置 "
                    "NEWHUMAN_EDIT_PASSWORD 后重启服务。",
                )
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
    host = socket.client.host if socket.client else "?"
    if settings.edit_password:
        provided = (socket.query_params.get("pw") or socket.headers.get("x-edit-password") or "").strip()
        if not hmac.compare_digest(provided, settings.edit_password):
            await socket.close(code=1008)  # policy violation
            return
    elif host not in _LOOPBACK:
        # No password configured: don't leak session ids to the network.
        await socket.close(code=1008)
        return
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
    except Exception:  # noqa: BLE001
        log.exception("health probe failed")
        return {"ok": False, "model": settings.post_model,
                "error": "模型调用失败，请查看服务日志。"}


# ---------- validation, probes, audit, diagnostics, ops ----------

@app.post("/api/settings/validate")
async def validate_settings(request: Request):
    """Check values without writing, using the exact save-time coercion."""
    from newhuman.settings import FIELDS, WRITABLE, coerce_writable
    from newhuman.providers import load_providers

    body = await request.json()
    if not isinstance(body, dict):
        raise HTTPException(400, "请求格式不对，需要传一个 JSON 对象。")
    unknown = sorted(k for k in body if k not in FIELDS)
    _, errors = coerce_writable(body)
    for key, raw in body.items():
        if key.endswith("_provider") and raw not in ("", None, "default"):
            if raw not in {p.get("id") for p in load_providers(settings.data_root)}:
                meta = FIELDS.get(key, {})
                errors[key] = f"「{meta.get('label', key)}」指向的供应商不存在。"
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
    except Exception:  # noqa: BLE001
        log.exception("provider probe failed provider=%s", p["id"])
        return {"ok": False, "provider": p["id"],
                "error": "没能连上供应商，请检查 Base URL 与密钥（详见服务日志）。"}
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
        from newhuman.settings import coerce_writable
        clean, errors = coerce_writable(incoming_settings)
        if errors:
            raise HTTPException(400, {"errors": errors})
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
            pid = str(item["id"]).strip()
            if not all(c.isalnum() or c in "-_" for c in pid):
                continue
            if pid in existing:
                continue  # never overwrite credentials silently
            upsert_provider(settings.data_root, {
                "id": pid, "name": item.get("name") or pid,
                "base_url": item.get("base_url") or "",
                "enabled": bool(item.get("enabled", True)),
            })
            n += 1
        applied["providers"] = n

    append_audit(settings.data_root, {"source": "web", "action": "config.import", "fields": applied})
    return {"ok": True, "applied": applied}
