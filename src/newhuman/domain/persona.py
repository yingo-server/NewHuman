from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class PersonaTrait(BaseModel):
    name: str
    behavior: str


class Persona(BaseModel):
    name: str = "Assistant"
    background: str = ""
    traits: list[PersonaTrait] = Field(default_factory=list)
    cares: list[str] = Field(default_factory=list)
    ignores: list[str] = Field(default_factory=list)
    flaws: list[str] = Field(default_factory=list)
    boundaries: str = "Do not invent facts not present in context."
    version: int = 1


class PersonaDiff(BaseModel):
    group_id: str
    from_version: int
    to_version: int
    patch: str
    authorized: bool = False
    created_at: int = Field(default_factory=int)


class AuthRecord(BaseModel):
    group_id: str
    version: int
    operator: str
    command: str
    created_at: int = Field(default_factory=int)
