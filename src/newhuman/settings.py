# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
from __future__ import annotations

import os

from pydantic import BaseModel


class Settings(BaseModel):
    openai_base_url: str = "https://api.openai.com/v1"
    openai_api_key: str = ""
    main_model: str = "gpt-4o-mini"
    post_model: str = "gpt-4o-mini"
    edit_model: str = "gpt-4o-mini"
    embed_model: str = "text-embedding-3-small"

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
    debounce_seconds: float = 3.0

    rate_user_window: int = 10
    rate_user_limit: int = 12
    rate_user_minute: int = 40
    rate_group_minute: int = 240

    web_host: str = "0.0.0.0"
    web_port: int = 3005

    @classmethod
    def from_env(cls) -> "Settings":
        def envc(key: str, default: str) -> str:
            return os.getenv(key, default)

        return cls(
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
            debounce_seconds=float(envc("NEWHUMAN_DEBOUNCE", "3")),
            web_port=int(envc("NEWHUMAN_WEB_PORT", "3005")),
        )
