# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
from __future__ import annotations

import json
import os
from pathlib import Path

from pydantic import BaseModel


OVERRIDES_FILE = "overrides.json"

# Fields the console may change at runtime. Env still provides the defaults.
WRITABLE = {
    "openai_base_url", "main_model", "post_model", "edit_model",
    "model_fallbacks", "thinking_main", "thinking_post", "thinking_edit",
    "max_tokens_main", "max_tokens_post", "max_tokens_edit",
    "debounce_seconds", "rate_user_window", "rate_user_limit",
    "rate_user_minute", "rate_group_minute",
    "embed_model", "memory_mode",
}

# Changing these requires a process restart: their values are captured when
# App/LLMClient/RateLimiter/Debouncer are constructed.
RESTART_REQUIRED = {
    "openai_base_url", "debounce_seconds", "rate_user_window",
    "rate_user_limit", "rate_user_minute", "rate_group_minute",
}


def _load_dotenv() -> None:
    """Populate os.environ from .env without overriding existing variables."""
    from pathlib import Path

    candidates = []
    explicit = os.getenv("NEWHUMAN_ENV_FILE")
    if explicit:
        candidates.append(Path(explicit))
    candidates.append(Path.cwd() / ".env")
    candidates.append(Path(__file__).resolve().parents[2] / ".env")

    for path in candidates:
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


class Settings(BaseModel):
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
    debounce_seconds: float = 3.0

    rate_user_window: int = 10
    rate_user_limit: int = 12
    rate_user_minute: int = 40
    rate_group_minute: int = 240

    web_host: str = "0.0.0.0"
    web_port: int = 3005

    def overrides_path(self) -> Path:
        return Path(self.data_root) / OVERRIDES_FILE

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
            current[key] = value
            setattr(self, key, value)
            written[key] = value
        path.write_text(
            json.dumps(current, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return written

    @classmethod
    def from_env(cls) -> "Settings":
        """Load .env first, then real environment variables on top of it."""
        _load_dotenv()

        def envc(key: str, default: str) -> str:
            return os.getenv(key, default)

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
            max_tokens_main=int(envc("NEWHUMAN_MAX_TOKENS_MAIN", "1400")),
            max_tokens_post=int(envc("NEWHUMAN_MAX_TOKENS_POST", "800")),
            max_tokens_edit=int(envc("NEWHUMAN_MAX_TOKENS_EDIT", "600")),
            edit_password=envc("NEWHUMAN_EDIT_PASSWORD", ""),
            data_root=envc("NEWHUMAN_DATA_ROOT", "data"),
            prompt_dir=envc("NEWHUMAN_PROMPT_DIR", "data/prompts"),
            embed_model=envc("NEWHUMAN_EMBED_MODEL", "bge-m3"),
            memory_mode=envc("NEWHUMAN_MEMORY_MODE", "auto"),
            debounce_seconds=float(envc("NEWHUMAN_DEBOUNCE", "3")),
            web_port=int(envc("NEWHUMAN_WEB_PORT", "3005")),
        )
        instance.apply_overrides()
        return instance
