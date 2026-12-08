# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""Operational, version and capability endpoints."""
from __future__ import annotations

import subprocess

from fastapi import APIRouter, HTTPException

from newhuman.web.state import settings

router = APIRouter(tags=["ops"])


@router.get("/api/qq/capabilities")
async def qq_capabilities():
    """What the QQ official SDK actually delivers."""
    return {
        "protocol": "qq_official",
        "group_at_messages": True,
        "all_group_messages": False,
        "note": "QQ 官方机器人只能收到群内 @ 机器人的消息；未 @ 的普通群消息不会下发。",
        "sdk_events": ["GROUP_AT_MESSAGE_CREATE"],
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
        "api_key": bool(settings.openai_api_key),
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
