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


@runtime_checkable
class RecallPort(Protocol):
    """Recall relevant past lines for a session (I1 Scene 补全).

    Implementations may return an empty list when recall is unavailable; the
    TurnService falls back to ``_EmptyRecall`` when no port is injected.
    """

    async def recall(self, session_id: str, query: str, limit: int = 5) -> list[str]: ...
