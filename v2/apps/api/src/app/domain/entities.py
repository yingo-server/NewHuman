"""Pure domain value objects and enums (no IO dependencies)."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator

Status = str  # runtime status of a model/provider, e.g. "active"


class ProviderKind(StrEnum):
    openai = "openai"
    anthropic = "anthropic"
    gemini = "gemini"
    azure = "azure"
    custom = "custom"


class MemoryMode(StrEnum):
    off = "off"
    manual = "manual"
    auto = "auto"


class ModelView(BaseModel):
    id: str
    name: str
    provider_id: str
    label: str | None = None
    context_window: int | None = None
    status: str = "active"


class ModelCreate(BaseModel):
    id: str | None = None
    name: str = Field(min_length=1, max_length=200)
    provider_id: str = Field(min_length=1, max_length=200)
    label: str | None = Field(default=None, max_length=200)
    context_window: int | None = Field(default=None, ge=1)


class ModelPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    provider_id: str | None = Field(default=None, min_length=1, max_length=200)
    label: str | None = Field(default=None, max_length=200)
    context_window: int | None = Field(default=None, ge=1)
    status: str | None = Field(default=None, max_length=32)


class ProviderView(BaseModel):
    id: str
    name: str
    base_url: str
    kind: ProviderKind = ProviderKind.custom
    has_api_key: bool = False
    status: str = "active"


class ProviderCreate(BaseModel):
    id: str | None = None
    name: str = Field(min_length=1, max_length=200)
    base_url: str = Field(min_length=1, max_length=1000)
    api_key: str = Field(default="", max_length=4000)
    kind: ProviderKind = ProviderKind.custom


class ProviderPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    base_url: str | None = Field(default=None, min_length=1, max_length=1000)
    api_key: str | None = Field(default=None, max_length=4000)
    kind: ProviderKind | None = None
    status: str | None = Field(default=None, max_length=32)


class SettingSpec(BaseModel):
    type: str
    default: Any
    enum: tuple[Any, ...] | None = None
    ge: float | None = None
    le: float | None = None
    secret: bool = False


class ChannelKind(StrEnum):
    outbox = "outbox"
    onebot = "onebot"
    qq_official = "qq_official"


SETTINGS_SCHEMA: dict[str, SettingSpec] = {
    "main_model": SettingSpec(type="string", default="auto"),
    "post_model": SettingSpec(type="string", default="auto"),
    "edit_model": SettingSpec(type="string", default="auto"),
    "debounce_seconds": SettingSpec(type="number", default=3, ge=0, le=3600),
    "memory_mode": SettingSpec(
        type="string", default=MemoryMode.off.value, enum=tuple(m.value for m in MemoryMode)
    ),
    # Runtime delivery channel — editable from the WebUI (stored in the DB,
    # no .env switching between test and production).
    "channel": SettingSpec(
        type="string",
        default=ChannelKind.outbox.value,
        enum=tuple(k.value for k in ChannelKind),
    ),
    "onebot_base_url": SettingSpec(type="string", default=""),
    "onebot_token": SettingSpec(type="string", default="", secret=True),
    "onebot_timeout": SettingSpec(type="number", default=10, ge=1, le=120),
    "qq_app_id": SettingSpec(type="string", default=""),
    "qq_app_secret": SettingSpec(type="string", default="", secret=True),
    "qq_active_message": SettingSpec(type="boolean", default=False),
}


def _as_utc(value: datetime) -> datetime:
    """Normalize naive/aware datetimes to UTC for consistent ISO-8601 output."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class SessionView(BaseModel):
    id: str
    bot_id: str
    title: str
    kind: str
    created_at: datetime
    last_active_at: datetime
    in_count: int = 0
    out_count: int = 0

    _utc_times = field_validator("created_at", "last_active_at")(_as_utc)


class MessageView(BaseModel):
    id: str
    session_id: str
    ts: datetime
    direction: str
    sender_id: str
    sender_name: str
    text: str
    status: str = "sent"

    _utc_ts = field_validator("ts")(_as_utc)


class AuditView(BaseModel):
    id: int
    actor: str
    action: str
    target: str
    created_at: datetime
    secret_value: bool = False

    _utc_time = field_validator("created_at")(_as_utc)


class SettingSchemaItem(BaseModel):
    key: str
    type: str
    default: Any
    enum: list[Any] | None = None
    ge: float | None = None
    le: float | None = None
    secret: bool = False


def settings_schema_items() -> list[SettingSchemaItem]:
    """Serialize SETTINGS_SCHEMA into a JSON-safe, stable description."""
    return [
        SettingSchemaItem(
            key=key,
            type=spec.type,
            default=spec.default,
            enum=list(spec.enum) if spec.enum is not None else None,
            ge=spec.ge,
            le=spec.le,
            secret=spec.secret,
        )
        for key, spec in SETTINGS_SCHEMA.items()
    ]
