# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""Provider and model discovery routes."""
from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, HTTPException, Request

from newhuman.providers import (
    cached_models, detect_capabilities, ensure_default_provider,
    load_providers, public_provider, refresh_all_models, remove_provider,
    resolve_provider, upsert_provider,
)
from newhuman.web.state import settings

router = APIRouter()
log = logging.getLogger("newhuman.web.providers")

@router.get("/api/providers")
def providers_list():
    from newhuman.providers import ensure_default_provider
    items = [public_provider(x) for x in ensure_default_provider(settings.data_root, settings)]
    return {"providers": items}

@router.post("/api/providers")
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

@router.delete("/api/providers/{provider_id}")
def providers_delete(provider_id: str):
    if provider_id == "default":
        raise HTTPException(400, "主接口不能删除；请先指定另一个默认供应商。")
    if not remove_provider(settings.data_root, provider_id):
        raise HTTPException(404, "找不到这个 Provider。")
    return {"ok": True}


@router.get("/api/model-registry")
def model_registry():
    from newhuman.providers import load_model_registry, public_model
    return {"models": [public_model(m) for m in load_model_registry(settings.data_root)]}


@router.post("/api/model-registry")
async def model_registry_save(request: Request):
    from newhuman.providers import (
        load_providers, load_model_registry, public_model, upsert_model_registry,
    )
    body = await request.json()
    if not isinstance(body, dict) or not str(body.get("model") or "").strip():
        raise HTTPException(400, "请填写模型名称。")
    provider = str(body.get("provider") or "default").strip()
    known = {p.get("id") for p in load_providers(settings.data_root)} | {"default"}
    if provider not in known:
        raise HTTPException(400, "供应商不存在，请先在供应商页添加。")
    try:
        items = upsert_model_registry(settings.data_root, body)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    mid = str(body.get("id") or "").strip()
    saved = next((public_model(m) for m in items if m.get("id") == mid), None)
    if saved is None:
        saved = public_model(items[-1])
    return {"ok": True, "model": saved,
            "models": [public_model(m) for m in load_model_registry(settings.data_root)]}


@router.delete("/api/model-registry/{model_id}")
def model_registry_delete(model_id: str):
    from newhuman.providers import remove_model_registry
    if not remove_model_registry(settings.data_root, model_id):
        raise HTTPException(404, "找不到这个模型 ID。")
    return {"ok": True}

@router.get("/api/models")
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
    except Exception:  # noqa: BLE001
        log.exception("model list failed provider=%s", p["id"])
        raise HTTPException(400, "没能获取模型列表，请检查 Base URL 与密钥（详见服务日志）。")
    return {"provider": p["id"], "models": [
        {"id": mid, "capabilities": detect_capabilities(mid)} for mid in ids
    ]}

@router.post("/api/models/refresh")
async def models_refresh():
    from newhuman.providers import refresh_all_models
    return await __import__("asyncio").to_thread(refresh_all_models, settings.data_root, settings)


