# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path

from pydantic import BaseModel, ConfigDict


OVERRIDES_FILE = "overrides.json"
PROFILES_FILE = "profiles.json"

# Fields the console may change at runtime. Env still provides the defaults.
WRITABLE = {
    "main_model", "post_model", "edit_model",
    "model_fallbacks", "thinking_main", "thinking_post", "thinking_edit",
    "max_tokens_main", "max_tokens_post", "max_tokens_edit",
    "debounce_seconds", "rate_user_window", "rate_user_limit",
    "rate_user_minute", "rate_group_minute",
    "embed_model", "memory_mode",
    "main_provider", "post_provider", "edit_provider", "embed_provider",
    "vision_model", "vision_enabled",
    "fast_path_enabled", "fast_path_modes", "fast_path_audit",
    "mode_detection", "flame_model", "debate_model",
    "flame_provider", "debate_provider",
    "flame_max_tokens", "debate_max_tokens",
}

# Changing these requires a process restart: their values are captured when
# App/LLMClient/RateLimiter/Debouncer are constructed.
FIELDS = {
    "main_model": {"label": "主对话模型", "type": "str", "group": "models"},
    "post_model": {"label": "后处理模型", "type": "str", "group": "models"},
    "edit_model": {"label": "改人格模型", "type": "str", "group": "models"},
    "model_fallbacks": {"label": "回退模型链", "type": "str", "group": "models", "help": "逗号分隔，主模型失败时依次尝试。"},
    "thinking_main": {"label": "主对话思考强度", "type": "enum", "enum": ["off","none","minimal","low","medium","high"], "group": "models"},
    "thinking_post": {"label": "后处理思考强度", "type": "enum", "enum": ["off","none","minimal","low","medium","high"], "group": "models"},
    "thinking_edit": {"label": "改人格思考强度", "type": "enum", "enum": ["off","none","minimal","low","medium","high"], "group": "models"},
    "max_tokens_main": {"label": "主对话最大输出", "type": "int", "unit": "Token", "min": 16, "max": 32000, "group": "models"},
    "max_tokens_post": {"label": "后处理最大输出", "type": "int", "unit": "Token", "min": 16, "max": 32000, "group": "models"},
    "max_tokens_edit": {"label": "改人格最大输出", "type": "int", "unit": "Token", "min": 16, "max": 32000, "group": "models"},
    "debounce_seconds": {"label": "消息合并等待", "type": "float", "unit": "秒", "min": 0, "max": 60, "group": "chat", "restart": True, "help": "群友连发几条时，等这么久再一起回复；0 表示不合并。"},
    "rate_user_window": {"label": "单用户窗口", "type": "int", "unit": "秒", "min": 1, "max": 3600, "group": "chat", "restart": True},
    "rate_user_limit": {"label": "窗口内最多", "type": "int", "unit": "条", "min": 1, "max": 1000, "group": "chat", "restart": True},
    "rate_user_minute": {"label": "单用户每分钟", "type": "int", "unit": "条", "min": 1, "max": 10000, "group": "chat", "restart": True},
    "rate_group_minute": {"label": "单群每分钟", "type": "int", "unit": "条", "min": 1, "max": 100000, "group": "chat", "restart": True},
    "embed_model": {"label": "Embedding model", "type": "str", "group": "memory", "help": "留空则不启用向量检索。"},
    "memory_mode": {"label": "Memory mode", "type": "enum", "enum": ["auto","vector","window"], "group": "memory", "help": "auto：有向量模型就检索旧对话，失败退回最近消息。"},
    "main_provider": {"label": "主对话供应商", "type": "str", "group": "models", "help": "default 表示主接口；也可填「供应商」页里的 ID。"},
    "post_provider": {"label": "后处理供应商", "type": "str", "group": "models", "help": "default 表示主接口；也可填「供应商」页里的 ID。"},
    "edit_provider": {"label": "改人格供应商", "type": "str", "group": "models", "help": "default 表示主接口；也可填「供应商」页里的 ID。"},
    "embed_provider": {"label": "向量供应商", "type": "str", "group": "memory", "help": "留空跟随 Embedding model 使用的接口；也可填「供应商」页里的 ID。"},
    "vision_model": {"label": "视觉模型", "type": "str", "group": "models", "help": "主模型没有视觉能力时，用这个模型识别图片；留空表示按主模型能力处理。"},
    "vision_enabled": {"label": "视觉能力", "type": "enum", "enum": ["auto","on","off"], "group": "models", "help": "auto=按模型能力；on=始终走视觉模型；off=关闭图片输入。"},
    "fast_path_enabled": {"restart": True, "label": "快速通道", "type": "bool", "group": "modes", "help": "骂战/辩论等模式先直接输出，再异步审查。"},
    "fast_path_modes": {"restart": True, "label": "快速通道模式", "type": "str", "group": "modes", "help": "逗号分隔：flame,debate,banter。"},
    "fast_path_audit": {"restart": True, "label": "快速通道后审", "type": "enum", "enum": ["off","warn","memo","warn+memo"], "group": "modes", "help": "输出后审查发现问题时：仅警告、写备忘，或两者。"},
    "mode_detection": {"restart": True, "label": "模式识别", "type": "enum", "enum": ["auto","off"], "group": "modes", "help": "auto=按当前消息自动识别骂战/辩论；off=全部使用普通模式。"},
    "flame_model": {"restart": True, "label": "骂战模型", "type": "str", "group": "modes", "help": "留空跟随主对话模型。"},
    "debate_model": {"restart": True, "label": "辩论模型", "type": "str", "group": "modes", "help": "留空跟随主对话模型。"},
    "flame_provider": {"restart": True, "label": "骂战供应商", "type": "str", "group": "modes", "help": "留空跟随主对话供应商。"},
    "debate_provider": {"restart": True, "label": "辩论供应商", "type": "str", "group": "modes", "help": "留空跟随主对话供应商。"},
    "flame_max_tokens": {"restart": True, "label": "骂战最大输出", "type": "int", "unit": "Token", "min": 16, "max": 4096, "group": "modes"},
    "debate_max_tokens": {"restart": True, "label": "辩论最大输出", "type": "int", "unit": "Token", "min": 16, "max": 8192, "group": "modes"},
}
RESTART_REQUIRED = {k for k, v in FIELDS.items() if v.get("restart")}


def coerce_writable(payload: dict) -> tuple[dict, dict[str, str]]:
    """Validate and coerce a settings payload against FIELDS.

    Returns ``(values, errors)``. Unknown / non-writable keys are dropped.
    Shared by the settings route and config import so a bulk import cannot
    bypass enum/range/type validation.
    """
    values: dict = {}
    errors: dict[str, str] = {}
    for key, raw in payload.items():
        if key not in WRITABLE:
            continue
        meta = FIELDS.get(key, {})
        label = meta.get("label", key)
        allowed = meta.get("enum")
        if allowed:
            low = str(raw).strip().lower()
            if low not in allowed:
                errors[key] = f"「{label}」只能是 {' / '.join(allowed)}。"
                continue
            values[key] = low
            continue
        if meta.get("type") == "bool":
            values[key] = raw if isinstance(raw, bool) else str(raw).strip().lower() in {"1", "true", "yes", "on"}
            continue
        if meta.get("type") in {"int", "float"}:
            unit = meta.get("unit")
            suffix = f"（{unit}）" if unit else ""
            try:
                if meta.get("type") == "float":
                    num: float | int = float(raw)
                else:
                    f = float(raw)
                    if not f.is_integer():
                        errors[key] = f"「{label}」要填整数{suffix}。"
                        continue
                    num = int(f)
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
            continue
        values[key] = "" if raw is None else str(raw).strip()
    return values, errors



def _env_candidates() -> list[Path]:
    """Ordered .env locations, shared by loading and writing."""
    candidates: list[Path] = []
    explicit = os.getenv("NEWHUMAN_ENV_FILE")
    if explicit:
        candidates.append(Path(explicit))
    candidates.append(Path.cwd() / ".env")
    candidates.append(Path(__file__).resolve().parents[2] / ".env")
    return candidates


def resolve_env_file() -> Path:
    """Return the .env file the running app reads, for writing the edit password."""
    for path in _env_candidates():
        if path.is_file():
            return path
    return _env_candidates()[-1]


def _load_dotenv() -> None:
    """Populate os.environ from .env without overriding existing variables."""
    for path in _env_candidates():
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
        return


def _atomic_write_json(path: Path, data: dict) -> None:
    """Write JSON atomically; keep one .bak so a crash cannot lose settings."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if path.exists():
        try:
            path.with_suffix(path.suffix + ".bak").write_bytes(path.read_bytes())
        except OSError:
            pass
    os.replace(tmp, path)


def append_audit(data_root: str | Path, entry: dict) -> None:
    """Append one settings change to an append-only audit log."""
    import time as _t

    path = Path(data_root) / "settings-audit.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"ts": int(_t.time()), **entry}
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


class Settings(BaseModel):
    model_config = ConfigDict(validate_assignment=True)

    openai_base_url: str = "https://api.openai.com/v1"
    openai_api_key: str = ""
    main_model: str = "gpt-4o-mini"
    post_model: str = "gpt-4o-mini"
    edit_model: str = "gpt-4o-mini"

    model_fallbacks: str = ""
    thinking_main: str = "off"
    thinking_post: str = "off"
    thinking_edit: str = "off"
    max_tokens_main: int = 1400
    max_tokens_post: int = 800
    max_tokens_edit: int = 600

    edit_password: str = ""
    data_root: str = "data"
    prompt_dir: str = "data/prompts"
    embed_model: str = "bge-m3"
    memory_mode: str = "auto"
    main_provider: str = "default"
    post_provider: str = "default"
    edit_provider: str = "default"
    embed_provider: str = "default"
    vision_model: str = ""
    vision_enabled: str = "auto"
    fast_path_enabled: bool = True
    fast_path_modes: str = "flame,debate"
    fast_path_audit: str = "warn+memo"
    mode_detection: str = "auto"
    flame_model: str = ""
    debate_model: str = ""
    flame_provider: str = ""
    debate_provider: str = ""
    flame_max_tokens: int = 220
    debate_max_tokens: int = 900
    debounce_seconds: float = 3.0

    rate_user_window: int = 10
    rate_user_limit: int = 12
    rate_user_minute: int = 40
    rate_group_minute: int = 240

    web_host: str = "0.0.0.0"
    web_port: int = 3005

    def overrides_path(self) -> Path:
        return Path(self.data_root) / OVERRIDES_FILE

    def profiles_path(self) -> Path:
        return Path(self.data_root) / PROFILES_FILE

    def load_profiles(self) -> dict:
        path = self.profiles_path()
        if not path.exists():
            return {"schema": 1, "active": "default", "profiles": {"default": {"name": "Default"}}}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("profiles"), dict):
                return data
        except Exception:
            pass
        return {"schema": 1, "active": "default", "profiles": {"default": {"name": "Default"}}}

    def save_profiles(self, data: dict) -> dict:
        _atomic_write_json(self.profiles_path(), data)
        return data

    def active_profile(self) -> dict:
        data = self.load_profiles()
        name = data.get("active", "default")
        profile = data.get("profiles", {}).get(name) or {}
        return {"name": name, **profile}

    def apply_profile(self, name: str) -> dict:
        data = self.load_profiles()
        if name not in data["profiles"]:
            raise KeyError(name)
        data["active"] = name
        self.save_profiles(data)
        profile = data["profiles"][name]
        values = {k: v for k, v in profile.items() if k in WRITABLE}
        # A profile switch replaces the override layer; it must not leave
        # fields from the previous profile behind.
        self.clear_overrides(None)
        fresh = type(self).from_env()
        for key in WRITABLE:
            if hasattr(fresh, key):
                setattr(self, key, getattr(fresh, key))
        self.write_overrides(values)
        return {"name": name, **profile}

    def apply_overrides(self) -> None:
        """Load console-written overrides on top of env values."""
        path = self.overrides_path()
        if not path.exists():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return
        for key, value in data.items():
            if key in WRITABLE and hasattr(self, key):
                try:
                    setattr(self, key, value)
                except Exception:
                    continue

    def write_overrides(self, values: dict) -> dict:
        """Persist only whitelisted keys; return what was written."""
        path = self.overrides_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        current = {}
        if path.exists():
            try:
                current = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                current = {}
        written = {}
        for key, value in values.items():
            if key not in WRITABLE:
                continue
            if FIELDS.get(key, {}).get("type") == "bool":
                value = value if isinstance(value, bool) else str(value).lower() in {"1", "true", "yes", "on"}
            current[key] = value
            setattr(self, key, value)
            written[key] = value
        _atomic_write_json(path, current)
        return written

    def overrides(self) -> dict:
        path = self.overrides_path()
        if not path.exists():
            return {}
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def clear_overrides(self, keys: list[str] | None) -> list[str]:
        """Remove specific overrides, or all overrides when keys is None."""
        path = self.overrides_path()
        if not path.exists():
            return []
        try:
            current = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            current = {}
        targets = list(current.keys()) if keys is None else list(keys)
        for key in targets:
            current.pop(key, None)
        _atomic_write_json(path, current)
        return targets

    @classmethod
    def from_env(cls) -> "Settings":
        """Load .env first, then real environment variables on top of it."""
        _load_dotenv()

        def envc(key: str, default: str) -> str:
            return os.getenv(key, default)

        def envnum(key: str, default, cast=int):
            raw = os.getenv(key)
            if raw is None or not str(raw).strip():
                return default
            try:
                return cast(raw)
            except (TypeError, ValueError):
                logging.getLogger("newhuman.settings").warning(
                    "invalid %s=%r; using default %r", key, raw, default)
                return default

        instance = cls(
            openai_base_url=envc("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            openai_api_key=envc("OPENAI_API_KEY", ""),
            main_model=envc("NEWHUMAN_MAIN_MODEL", "gpt-4o-mini"),
            post_model=envc("NEWHUMAN_POST_MODEL", "gpt-4o-mini"),
            edit_model=envc("NEWHUMAN_EDIT_MODEL", "gpt-4o-mini"),
            model_fallbacks=envc("NEWHUMAN_MODEL_FALLBACKS", ""),
            thinking_main=envc("NEWHUMAN_THINKING_MAIN", "off"),
            thinking_post=envc("NEWHUMAN_THINKING_POST", "off"),
            thinking_edit=envc("NEWHUMAN_THINKING_EDIT", "off"),
            max_tokens_main=envnum("NEWHUMAN_MAX_TOKENS_MAIN", 1400),
            max_tokens_post=envnum("NEWHUMAN_MAX_TOKENS_POST", 800),
            max_tokens_edit=envnum("NEWHUMAN_MAX_TOKENS_EDIT", 600),
            edit_password=envc("NEWHUMAN_EDIT_PASSWORD", ""),
            data_root=envc("NEWHUMAN_DATA_ROOT", "data"),
            prompt_dir=envc("NEWHUMAN_PROMPT_DIR", "data/prompts"),
            embed_model=envc("NEWHUMAN_EMBED_MODEL", "bge-m3"),
            memory_mode=envc("NEWHUMAN_MEMORY_MODE", "auto"),
            main_provider=envc("NEWHUMAN_MAIN_PROVIDER", "default"),
            post_provider=envc("NEWHUMAN_POST_PROVIDER", "default"),
            edit_provider=envc("NEWHUMAN_EDIT_PROVIDER", "default"),
            embed_provider=envc("NEWHUMAN_EMBED_PROVIDER", "default"),
            vision_model=envc("NEWHUMAN_VISION_MODEL", ""),
            vision_enabled=envc("NEWHUMAN_VISION_ENABLED", "auto"),
            fast_path_enabled=envc("NEWHUMAN_FAST_PATH", "1").strip().lower() in {"1", "true", "yes", "on"},
            fast_path_modes=envc("NEWHUMAN_FAST_PATH_MODES", "flame,debate"),
            fast_path_audit=envc("NEWHUMAN_FAST_PATH_AUDIT", "warn+memo").strip().lower(),
            mode_detection=envc("NEWHUMAN_MODE_DETECTION", "auto"),
            flame_model=envc("NEWHUMAN_FLAME_MODEL", ""),
            debate_model=envc("NEWHUMAN_DEBATE_MODEL", ""),
            flame_provider=envc("NEWHUMAN_FLAME_PROVIDER", ""),
            debate_provider=envc("NEWHUMAN_DEBATE_PROVIDER", ""),
            flame_max_tokens=envnum("NEWHUMAN_FLAME_MAX_TOKENS", 220),
            debate_max_tokens=envnum("NEWHUMAN_DEBATE_MAX_TOKENS", 900),
            debounce_seconds=envnum("NEWHUMAN_DEBOUNCE", 3.0, float),
            web_port=envnum("NEWHUMAN_WEB_PORT", 3005),
        )
        if not os.getenv("NEWHUMAN_PROMPT_DIR"):
            instance.prompt_dir = str(Path(instance.data_root) / "prompts")
        instance.apply_overrides()
        return instance
