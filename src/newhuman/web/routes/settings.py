# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""Prompt, settings, profile and memory routes."""
from __future__ import annotations

import json
import os

from fastapi import APIRouter, HTTPException, Request

from newhuman.providers import load_providers, resolve_provider
from newhuman.settings import FIELDS, RESTART_REQUIRED, WRITABLE, append_audit
from newhuman.web.state import require_edit_password, settings

router = APIRouter()


@router.get("/api/prompts/{name}")
def get_prompt(name: str):
    from newhuman.context import EDIT_SYSTEM, MAIN_SYSTEM, POST_SYSTEM
    from newhuman.store.prompt_store import PromptStore

    defaults = {"main": MAIN_SYSTEM, "post": POST_SYSTEM, "edit": EDIT_SYSTEM}
    if name not in defaults:
        raise HTTPException(404, "没有这个提示词。")
    store = PromptStore(settings.prompt_dir)
    return {"name": name, "text": store.get(f"{name}.txt", defaults[name]),
            "custom": store.path(f"{name}.txt").exists()}


@router.post("/api/prompts/{name}")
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


@router.post("/api/prompts/{name}/reset")
def reset_prompt(name: str, request: Request):
    from newhuman.store.prompt_store import PromptStore

    if name not in ("main", "post", "edit"):
        raise HTTPException(404, "没有这个提示词。")
    require_edit_password(request)
    PromptStore(settings.prompt_dir).reset(f"{name}.txt")
    return {"ok": True}



@router.post("/api/settings")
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



@router.post("/api/settings/password")
def set_password(password: str = ""):
    """Edit password is CLI-only by policy; report the supported path."""
    raise HTTPException(
        405,
        "编辑口令不支持通过 API 修改。请在本机终端运行 `newhuman console`，选择 [17] password 修改，然后重启服务。",
    )


@router.post("/api/memory/probe")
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


@router.get("/api/profiles")
def profiles_list():
    data = settings.load_profiles()
    return {"active": data.get("active", "default"),
            "profiles": [{"id": k, **v} for k, v in data.get("profiles", {}).items()]}

@router.post("/api/profiles")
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

@router.post("/api/profiles/{pid}/activate")
def profiles_activate(pid: str):
    try:
        return {"ok": True, "profile": settings.apply_profile(pid)}
    except KeyError:
        raise HTTPException(404, "找不到这个方案。")

@router.delete("/api/profiles/{pid}")
def profiles_delete(pid: str):
    data = settings.load_profiles()
    if pid == "default" or pid not in data["profiles"]:
        raise HTTPException(400, "默认方案不能删除，或方案不存在。")
    data["profiles"].pop(pid, None)
    if data.get("active") == pid:
        data["active"] = "default"
    settings.save_profiles(data)
    return {"ok": True}

@router.get("/api/settings")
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


@router.delete("/api/settings/{key}")
def delete_setting(key: str):
    from newhuman.settings import FIELDS
    if key not in FIELDS:
        raise HTTPException(404, "没有这个设置项。")
    settings.clear_overrides([key])
    fresh = type(settings).from_env()
    if hasattr(fresh, key):
        setattr(settings, key, getattr(fresh, key))
    return {"ok": True, "cleared": key}


@router.post("/api/settings/reset")
def reset_settings():
    from newhuman.settings import FIELDS, RESTART_REQUIRED as RESTART_FIELDS
    settings.clear_overrides(None)
    fresh = type(settings).from_env()
    for key in FIELDS:
        if hasattr(fresh, key):
            setattr(settings, key, getattr(fresh, key))
    return {"ok": True, "restart_required": sorted(RESTART_FIELDS)}


@router.post("/api/memory/rebuild")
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


