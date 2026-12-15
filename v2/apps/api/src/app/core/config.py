"""Configuration loaded from environment (prefix ``NEWHUMAN_``)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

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
    # E: standalone workers set NEWHUMAN_WORKER_IN_PROCESS=false so the API
    # process never competes for turns with them.
    worker_in_process: bool = Field(default=True)
    # B: stale (non-terminal) turn recovery policy.  "failed" is used by the
    # worker: recovery settles the turn as failed/partial instead of replaying
    # it, which keeps already-sent outbox segments from being sent twice.
    worker_stale_after: float = Field(default=300.0, gt=0)
    worker_recover_interval: float = Field(default=30.0, gt=0)
    # A: outbound channel selection.  "outbox" keeps the reference
    # implementation's simulated delivery; "onebot" posts to OneBot v11 HTTP.
    channel: Literal["outbox", "onebot"] = Field(default="outbox")
    onebot_base_url: str = Field(default="")
    onebot_token: str = Field(default="")
    onebot_timeout: float = Field(default=10.0, gt=0)


@lru_cache
def get_settings() -> Settings:
    return Settings()
