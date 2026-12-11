# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""Operational, version and capability endpoints."""
from __future__ import annotations

import subprocess

from fastapi import APIRouter, HTTPException

from newhuman.web.state import settings
from newhuman.providers import resolve_provider

router = APIRouter(tags=["ops"])


@router.get("/api/qq/capabilities")
async def qq_capabilities():
    """What the QQ official SDK actually delivers."""
    return {
        "protocol": "qq_official",
        "group_at_messages": True,
        "all_group_messages": True,
        "all_group_requires_owner": True,
        "active_messages": True,
        "passive_ttl_seconds": 3600,
        "passive_replies": 5,
        "passive_replies_admin": 50,
        "rich_media": ["image", "audio", "video", "file"],
        "rich_media_upload": "chunked or whole-file; msg_type=7 with file_info",
        "note": "群主/管理员授权后可获取普通群消息；主动消息受用户开关和每日配额限制。富媒体需先上传拿 file_info。",
        "sdk_events": ["GROUP_AT_MESSAGE_CREATE", "GROUP_MESSAGE_CREATE"],
    }


@router.get("/api/version")
def version():
    from newhuman.version import AUTHOR, COPYRIGHT, LICENSE_ID, VERSION_DISPLAY, __version__

    return {
        "version": __version__,
        "display": VERSION_DISPLAY,
        "author": AUTHOR,
        "copyright": COPYRIGHT,
        "license": LICENSE_ID,
    }


@router.get("/api/ops")
def ops_info():
    from newhuman.version import AUTHOR, LICENSE_ID, VERSION_DISPLAY, __version__ as VERSION

    return {
        "version": VERSION,
        "display": VERSION_DISPLAY,
        "author": AUTHOR,
        "license": LICENSE_ID,
        "units": ["newhuman-web", "newhuman-qq"],
    }


@router.get("/api/diagnostics")
async def diagnostics():
    """One-shot health report used by the ops panel."""
    from newhuman.llm.client import LLMClient
    from newhuman.providers import load_providers, public_provider
    from newhuman.settings import RESTART_REQUIRED
    from newhuman.store.repo import load_bots

    checks: dict[str, object] = {
        "api_key": bool(resolve_provider(settings.data_root, settings, "default").get("api_key")),
        "edit_password": bool(settings.edit_password),
        "providers": len(load_providers(settings.data_root)),
        "bots": len(load_bots(settings.data_root)),
        "pending_restart": sorted(set(settings.overrides().keys()) & RESTART_REQUIRED),
    }
    try:
        vec = await LLMClient(settings).embed("ping")
        checks["embedding"] = bool(vec)
        checks["embedding_dim"] = len(vec) if vec else 0
    except Exception:
        checks["embedding"] = False
    return {
        "ok": True,
        "checks": checks,
        "models": {
            "main": settings.main_model,
            "post": settings.post_model,
            "edit": settings.edit_model,
            "embed": settings.embed_model,
            "vision": settings.vision_model or None,
        },
        "providers": [public_provider(p) for p in load_providers(settings.data_root)],
    }


@router.get("/api/ops/services")
def ops_services():
    """Report systemd unit state without changing anything."""
    out = {}
    for unit in ("newhuman-web", "newhuman-qq"):
        try:
            r = subprocess.run(["systemctl", "is-active", unit], capture_output=True, timeout=5)
            out[unit] = r.stdout.decode().strip() or "unknown"
        except Exception:
            out[unit] = "unknown"
    return {"units": out}


@router.post("/api/ops/restart")
def ops_restart(unit: str = "newhuman-web"):
    """Restart one managed unit. The auth middleware guards this route."""
    if unit not in ("newhuman-web", "newhuman-qq"):
        raise HTTPException(400, "只能重启 NewHuman 自己的服务。")
    try:
        subprocess.run(["systemctl", "restart", unit], check=True, timeout=25)
    except Exception as exc:
        raise HTTPException(500, f"重启失败：{str(exc)[:120]}")
    return {"ok": True, "unit": unit}


@router.get("/api/system")
def system_info():
    from newhuman.infra.db import stats
    from newhuman.version import VERSION_DISPLAY, __version__

    return {"version": __version__, "display": VERSION_DISPLAY, "db": stats(settings.data_root)}


@router.get("/api/health/ready")
def readiness():
    from newhuman.infra.db import stats
    from newhuman.providers import resolve_provider

    db = stats(settings.data_root)
    try:
        provider = resolve_provider(settings.data_root, settings, "default")
        key_ok = bool(provider.get("api_key"))
    except Exception:
        key_ok = False
    return {"ok": key_ok, "db": db, "provider_key": key_ok}


@router.get("/api/turns")
def turns(limit: int = 20):
    from newhuman.infra.db import recent_turns

    return {"turns": recent_turns(settings.data_root, limit)}
