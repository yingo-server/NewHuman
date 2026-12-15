"""Ports for generation (LLM) and outbound delivery (channel)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.domain.turn import LLMResult


@runtime_checkable
class LLMPort(Protocol):
    async def generate(self, system: str, user: str) -> LLMResult: ...


@runtime_checkable
class ChannelPort(Protocol):
    async def send(self, session: str, text: str) -> None: ...
