from __future__ import annotations

import os
from pydantic import BaseModel


class Settings(BaseModel):
    openai_base_url: str = "https://api.openai.com/v1"
    openai_api_key: str = ""
    main_model: str = "gpt-4o-mini"
    post_model: str = "gpt-4o-mini"
    edit_model: str = "gpt-4o-mini"
    model_fallbacks: str = ""
    max_tokens_main: int = 900
    max_tokens_post: int = 400
    max_tokens_edit: int = 600
    thinking_main: str = "off"
    thinking_post: str = "off"
    thinking_edit: str = "off"
    embed_model: str = "text-embedding-3-small"
    edit_password: str = ""
    state_path: str = "data/state.json"
    log_dir: str = "data/logs"
    prompt_dir: str = "data/prompts"
    chroma_path: str = "data/chroma"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            openai_base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            openai_api_key=os.getenv("OPENAI_API_KEY", ""),
            main_model=os.getenv("NEWHUMAN_MAIN_MODEL", "gpt-4o-mini"),
            post_model=os.getenv("NEWHUMAN_POST_MODEL", "gpt-4o-mini"),
            edit_model=os.getenv("NEWHUMAN_EDIT_MODEL", "gpt-4o-mini"),
            model_fallbacks=os.getenv("NEWHUMAN_MODEL_FALLBACKS", ""),
            max_tokens_main=int(os.getenv("NEWHUMAN_MAX_TOKENS_MAIN", "900")),
            max_tokens_post=int(os.getenv("NEWHUMAN_MAX_TOKENS_POST", "400")),
            max_tokens_edit=int(os.getenv("NEWHUMAN_MAX_TOKENS_EDIT", "600")),
            thinking_main=os.getenv("NEWHUMAN_THINKING_MAIN", "off"),
            thinking_post=os.getenv("NEWHUMAN_THINKING_POST", "off"),
            thinking_edit=os.getenv("NEWHUMAN_THINKING_EDIT", "off"),
            embed_model=os.getenv("NEWHUMAN_EMBED_MODEL", "text-embedding-3-small"),
            edit_password=os.getenv("NEWHUMAN_EDIT_PASSWORD", ""),
            state_path=os.getenv("NEWHUMAN_STATE_PATH", "data/state.json"),
            log_dir=os.getenv("NEWHUMAN_LOG_DIR", "data/logs"),
            prompt_dir=os.getenv("NEWHUMAN_PROMPT_DIR", "data/prompts"),
            chroma_path=os.getenv("NEWHUMAN_CHROMA_PATH", "data/chroma"),
        )
