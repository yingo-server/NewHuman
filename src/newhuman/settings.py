from __future__ import annotations

from pydantic import BaseModel


class Settings(BaseModel):
    openai_base_url: str = "https://api.openai.com/v1"
    openai_api_key: str = ""
    main_model: str = "gpt-4o-mini"
    post_model: str = "gpt-4o-mini"
    embed_model: str = "text-embedding-3-small"
    db_path: str = "data/newhuman.db"
    chroma_path: str = "data/chroma"
