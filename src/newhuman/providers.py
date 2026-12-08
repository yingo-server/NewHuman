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


def public_provider(item: dict[str, Any]) -> dict[str, Any]:
    out = dict(item)
    secret = out.get("api_key") or ""
    out["has_api_key"] = bool(secret)
    out.pop("api_key", None)
    return out


def resolve_provider(pid: str, data_root: str | Path, settings) -> dict[str, str]:
    """Return base_url/api_key for a provider id.

    Empty id or 'default' uses the main OpenAI-compatible endpoint from env.
    """
    if not pid or pid == "default":
        return {
            "id": "default",
            "base_url": settings.openai_base_url,
            "api_key": settings.openai_api_key or "EMPTY",
        }
    for item in load_providers(data_root):
        if item.get("id") != pid:
            continue
        key = str(item.get("api_key") or "")
        env_name = str(item.get("api_key_env") or "").strip()
        if not key and env_name:
            key = os.getenv(env_name, "")
        return {
            "id": pid,
            "base_url": str(item.get("base_url") or settings.openai_base_url),
            "api_key": key or "EMPTY",
        }
    return {
        "id": "default",
        "base_url": settings.openai_base_url,
        "api_key": settings.openai_api_key or "EMPTY",
    }


def detect_capabilities(model_id: str) -> dict[str, bool]:
    m = (model_id or "").lower()
    return {
        "chat": True,
        "vision": any(k in m for k in ("vision", "vl", "multimodal", "4o", "claude-3", "gemini", "qwen-vl")),
        "embedding": any(k in m for k in ("embed", "bge", "e5", "text-embedding")),
        "reasoning": any(k in m for k in ("reasoning", "r1", "o1", "o3", "thinking", "hy4")),
    }
