# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

PROVIDERS_FILE = "providers.json"


def providers_path(data_root: str | Path) -> Path:
    return Path(data_root) / PROVIDERS_FILE


def load_providers(data_root: str | Path) -> list[dict[str, Any]]:
    path = providers_path(data_root)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    items = data.get("providers") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    return [x for x in items if isinstance(x, dict) and x.get("id")]


def save_providers(data_root: str | Path, items: list[dict[str, Any]]) -> None:
    path = providers_path(data_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps({"schema": 1, "providers": items}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def upsert_provider(data_root: str | Path, provider: dict[str, Any]) -> list[dict[str, Any]]:
    items = load_providers(data_root)
    pid = str(provider.get("id") or "").strip()
    if not pid:
        raise ValueError("provider id is required")
    found = False
    for i, item in enumerate(items):
        if item.get("id") == pid:
            items[i] = {**item, **provider, "id": pid}
            found = True
            break
    if not found:
        items.append({**provider, "id": pid})
    save_providers(data_root, items)
    return items


def remove_provider(data_root: str | Path, pid: str) -> bool:
    items = load_providers(data_root)
    left = [x for x in items if x.get("id") != pid]
    if len(left) == len(items):
        return False
    save_providers(data_root, left)
    return True


def ensure_default_provider(data_root: str | Path, settings) -> list[dict[str, Any]]:
    """Persist the former env endpoint as an explicit provider once.

    After this migration the runtime never reads provider credentials from the
    environment; copying data/ to another host carries the same configuration.
    """
    items = load_providers(data_root)
    if providers_path(data_root).exists() and not items:
        raise RuntimeError("providers.json is unreadable; refusing to overwrite it")
    changed = False
    for item in items:
        if item.get("id") != "default":
            continue
        env_name = item.pop("api_key_env", None)
        if env_name:
            changed = True
            if not item.get("api_key"):
                item["api_key"] = os.getenv(str(env_name), "").strip()
        if item.get("builtin"):
            if not item.get("base_url") and getattr(settings, "openai_base_url", ""):
                item["base_url"] = settings.openai_base_url
                changed = True
            if not item.get("api_key") and getattr(settings, "openai_api_key", ""):
                item["api_key"] = settings.openai_api_key
                changed = True
            if "环境变量" in str(item.get("name", "")) or "env" in str(item.get("name", "")).lower():
                item["name"] = "Main endpoint"
                item["name_key"] = "providers.builtin_name"
                changed = True
    if changed:
        save_providers(data_root, items)
    if any(x.get("id") == "default" for x in items):
        return items
    items.insert(0, {
        "id": "default",
        "name": "Main endpoint",
        "name_key": "providers.builtin_name",
        "base_url": getattr(settings, "openai_base_url", ""),
        "api_key": getattr(settings, "openai_api_key", ""),
        "enabled": True,
        "builtin": True,
    })
    save_providers(data_root, items)
    return items


def public_provider(item: dict[str, Any]) -> dict[str, Any]:
    """Whitelisted provider view. Never returns credentials or free-form keys."""
    return {
        "id": item.get("id", ""),
        "name": item.get("name") or item.get("id", ""),
        "name_key": item.get("name_key"),
        "base_url": item.get("base_url", ""),
        "enabled": bool(item.get("enabled", True)),
        "builtin": bool(item.get("builtin", False)),
        "has_api_key": bool(item.get("api_key")),
    }


def resolve_provider(data_root: str | Path, settings, pid: str = "default") -> dict[str, str]:
    """Resolve an explicit provider record from data/providers.json.

    No environment fallback: the default record is materialized by
    ensure_default_provider() during startup/migration.
    """
    want = (pid or "default").strip()
    items = ensure_default_provider(data_root, settings)
    for item in items:
        if str(item.get("id")) != want:
            continue
        return {
            "id": want,
            "base_url": str(item.get("base_url") or ""),
            "api_key": str(item.get("api_key") or ""),
        }
    raise KeyError(f"provider not configured: {want}")



def detect_capabilities(model_id: str) -> dict[str, bool]:
    m = (model_id or "").lower()
    return {
        "chat": True,
        "vision": any(k in m for k in ("vision", "vl", "multimodal", "4o", "claude-3", "gemini", "qwen-vl")),
        "embedding": any(k in m for k in ("embed", "bge", "e5", "text-embedding")),
        "reasoning": any(k in m for k in ("reasoning", "r1", "o1", "o3", "thinking", "hy4")),
    }

def refresh_models(data_root: str | Path, settings=None, timeout: float = 15.0) -> dict[str, Any]:
    """Fetch /models for each registered provider. Never prints secrets."""
    import httpx

    result: dict[str, Any] = {}
    for item in load_providers(data_root):
        pid = str(item.get("id") or "")
        base = str(item.get("base_url") or "").rstrip("/")
        key = str(item.get("api_key") or "")
        if not base:
            result[pid] = {"error": "没有配置接口地址"}
            continue
        try:
            resp = httpx.get(base + "/models",
                             headers={"Authorization": f"Bearer {key or 'EMPTY'}"},
                             timeout=timeout)
            data = resp.json()
            ids = [m.get("id") for m in (data.get("data") or []) if isinstance(m, dict)]
            result[pid] = {"model_count": len(ids), "models": ids[:20],
                           "capabilities": {m: detect_capabilities(m) for m in ids[:5]}}
        except Exception as exc:
            result[pid] = {"error": str(exc)[:120]}
    return {"providers": result}

MODELS_CACHE_FILE = "models_cache.json"

MODELS_REGISTRY_FILE = "models.json"


def models_registry_path(data_root: str | Path) -> Path:
    return Path(data_root) / MODELS_REGISTRY_FILE


def load_model_registry(data_root: str | Path) -> list[dict[str, Any]]:
    path = models_registry_path(data_root)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    items = data.get("models") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    return [x for x in items if isinstance(x, dict) and x.get("id")]


def save_model_registry(data_root: str | Path, items: list[dict[str, Any]]) -> None:
    path = models_registry_path(data_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps({"schema": 1, "models": items}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def make_model_id(name: str, taken: set[str] | None = None) -> str:
    """Derive a stable, unique id from a model name."""
    import re
    taken = taken or set()
    base = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")[:40] or "model"
    if base not in taken:
        return base
    import uuid
    while True:
        cand = f"{base}-{uuid.uuid4().hex[:4]}"
        if cand not in taken:
            return cand


def upsert_model_registry(data_root: str | Path, item: dict[str, Any]) -> list[dict[str, Any]]:
    items = load_model_registry(data_root)
    mid = str(item.get("id") or "").strip()
    model = str(item.get("model") or "").strip()
    if not model:
        raise ValueError("model name is required")
    if not mid:
        # Reuse an existing id for the same provider+model so re-adding the
        # same model updates it instead of creating a duplicate.
        for existing in items:
            if existing.get("model") == model and str(existing.get("provider") or "default") == str(item.get("provider") or "default"):
                mid = str(existing.get("id"))
                break
    if not mid:
        mid = make_model_id(model, {x.get("id") for x in items})
    record = {
        "id": mid,
        "model": model,
        "provider": str(item.get("provider") or "default").strip() or "default",
        "label": str(item.get("label") or "").strip(),
    }
    for i, existing in enumerate(items):
        if existing.get("id") == mid:
            items[i] = {**existing, **record, "id": mid}
            break
    else:
        items.append(record)
    save_model_registry(data_root, items)
    return items


def remove_model_registry(data_root: str | Path, mid: str) -> bool:
    items = load_model_registry(data_root)
    left = [x for x in items if x.get("id") != mid]
    if len(left) == len(items):
        return False
    save_model_registry(data_root, left)
    return True


def resolve_model_ref(data_root: str | Path, ref: str,
                      default_provider: str = "default") -> tuple[str, str]:
    """Map a configured model reference to (provider_id, real_model_name).

    A reference matching a registry id resolves to its provider + model name;
    anything else (legacy plain model names) falls back to default_provider.
    """
    ref = (ref or "").strip()
    if ref:
        for m in load_model_registry(data_root):
            if m.get("id") == ref:
                return (str(m.get("provider") or default_provider or "default"),
                        str(m.get("model") or ref))
    return (default_provider or "default", ref)


def public_model(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": item.get("id", ""),
        "model": item.get("model", ""),
        "provider": item.get("provider", "default"),
        "label": item.get("label", ""),
        "capabilities": detect_capabilities(str(item.get("model") or item.get("id") or "")),
    }



def models_cache_path(data_root: str | Path) -> Path:
    return Path(data_root) / MODELS_CACHE_FILE


def cache_models(data_root: str | Path, provider_id: str, models: list[str]) -> None:
    """Remember the last successful model list for a provider."""
    path = models_cache_path(data_root)
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except Exception:
        data = {}
    data.setdefault("schema", 1)
    data.setdefault("providers", {})[provider_id] = {
        "models": sorted({m for m in models if m}),
        "updated_at": int(__import__("time").time()),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def cached_models(data_root: str | Path) -> dict[str, Any]:
    path = models_cache_path(data_root)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return data.get("providers") or {}


def refresh_all_models(data_root: str | Path, settings, timeout: float = 15.0) -> dict[str, Any]:
    """Fetch every provider (including the built-in endpoint) and cache results."""
    out: dict[str, Any] = {}
    targets = ensure_default_provider(data_root, settings)
    import httpx
    for item in targets:
        pid = str(item.get("id") or "")
        if not pid:
            continue
        base = str(item.get("base_url") or "").rstrip("/")
        key = str(item.get("api_key") or "")
        if not base:
            out[pid] = {"error": "没有配置接口地址"}
            continue
        try:
            resp = httpx.get(base + "/models",
                             headers={"Authorization": f"Bearer {key or 'EMPTY'}"},
                             timeout=timeout)
            ids = [m.get("id") for m in (resp.json().get("data") or []) if isinstance(m, dict)]
            ids = [m for m in ids if m]
            cache_models(data_root, pid, ids)
            out[pid] = {"model_count": len(ids), "models": ids[:40],
                        "capabilities": {m: detect_capabilities(m) for m in ids[:8]}}
        except Exception as exc:
            out[pid] = {"error": str(exc)[:120]}
    return {"providers": out}
