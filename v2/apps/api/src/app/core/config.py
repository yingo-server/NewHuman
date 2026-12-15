"""Configuration loaded from environment (prefix ``NEWHUMAN_``)."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="NEWHUMAN_",
        env_file=".env",
        extra="ignore",
    )

    database_url: str = Field(default="sqlite+aiosqlite:///./newhuman.db")
    secret_key: str = Field(default="dev-secret-change-me")
    admin_password: str = Field(default="admin")
    fernet_key: str = Field(default="")
    token_ttl: int = Field(default=86400, ge=1)
    cors_origins: str = Field(default="http://localhost:5173,http://localhost")
    log_level: str = Field(default="INFO")
    # P3: in-process worker loop that drains queued turns.
    worker_enabled: bool = Field(default=True)
    worker_interval: float = Field(default=0.5, gt=0)


@lru_cache
def get_settings() -> Settings:
    return Settings()
