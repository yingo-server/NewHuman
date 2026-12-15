"""Default ChannelPort: records each send as an outbox delivery attempt.

There is no real QQ connection in the reference implementation.  The adapter
writes an outbox row with status sent/failed so every publication is an
auditable side effect (P5).  Tests may inject a controllable sender instead.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.core.security import new_id
from app.ports.repositories import OutboxRepository


class OutboxChannelAdapter:
    def __init__(self, outbox: OutboxRepository, session_id: str, turn_id: str) -> None:
        self.outbox = outbox
        self.session_id = session_id
        self.turn_id = turn_id

    async def send(self, session: str, text: str) -> None:
        await self.outbox.enqueue_many(
            [
                {
                    "id": new_id(),
                    "turn_id": self.turn_id,
                    "session_id": session,
                    "segment_index": 0,
                    "segment_count": 1,
                    "text": text,
                    "status": "sent",
                    "attempts": 1,
                }
            ]
        )


class CallableChannelAdapter:
    """Test-friendly channel: delegates to an injected async callable."""

    def __init__(self, sender: Callable[[str, str], Any]) -> None:
        self._sender = sender
        self.calls: list[tuple[str, str]] = []

    async def send(self, session: str, text: str) -> None:
        self.calls.append((session, text))
        result = self._sender(session, text)
        if hasattr(result, "__await__"):
            await result
