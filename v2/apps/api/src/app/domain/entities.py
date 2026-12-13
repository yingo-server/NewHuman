"""Pure domain value objects and enums (no IO dependencies)."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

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


SETTINGS_SCHEMA: dict[str, SettingSpec] = {
    "main_model": SettingSpec(type="string", default="auto"),
    "post_model": SettingSpec(type="string", default="auto"),
    "edit_model": SettingSpec(type="string", default="auto"),
    "debounce_seconds": SettingSpec(type="number", default=3, ge=0, le=3600),
    "memory_mode": SettingSpec(
        type="string", default=MemoryMode.off.value, enum=tuple(m.value for m in MemoryMode)
    ),
}
