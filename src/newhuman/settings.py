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
    disable_thinking: bool = False
    embed_model: str = "text-embedding-3-small"
    edit_password: str = ""
    state_path: str = "data/state.json"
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
            disable_thinking=os.getenv("NEWHUMAN_DISABLE_THINKING", "0") in {"1", "true", "yes"},
            embed_model=os.getenv("NEWHUMAN_EMBED_MODEL", "text-embedding-3-small"),
            edit_password=os.getenv("NEWHUMAN_EDIT_PASSWORD", ""),
            state_path=os.getenv("NEWHUMAN_STATE_PATH", "data/state.json"),
            chroma_path=os.getenv("NEWHUMAN_CHROMA_PATH", "data/chroma"),
        )
