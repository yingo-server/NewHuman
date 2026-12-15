"""Ports for generation (LLM) and outbound delivery (channel)."""

from __future__ import annotations

from collections.abc import Awaitable
from typing import Any, Protocol, runtime_checkable

from app.domain.turn import GateDecision, LLMResult


@runtime_checkable
class LLMPort(Protocol):
    async def generate(self, system: str, user: str) -> LLMResult: ...


@runtime_checkable
class ChannelPort(Protocol):
    async def send(self, session: str, text: str) -> None: ...


@runtime_checkable
class GatePort(Protocol):
    """Governance gate: audit one candidate against an immutable scene."""

    def audit(
        self, candidate: str, scene: dict[str, Any]
    ) -> GateDecision | Awaitable[GateDecision]: ...
