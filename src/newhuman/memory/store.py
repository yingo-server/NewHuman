from __future__ import annotations

from pathlib import Path

from newhuman.domain.events import PublishedMessage


class OwnFinalMemory:
    """Published-only memory. This is the bot's voice source."""

    def __init__(self, repository):
        self.repository = repository

    def recent(self, group_id: str, limit: int = 12) -> list[str]:
        return self.repository.recent_published(group_id, limit)

    def append(self, msg: PublishedMessage) -> None:
        self.repository.append_published(msg)


class CorrectionMemory:
    def __init__(self, repository):
        self.repository = repository

    def active(self, group_id: str) -> list[str]:
        return self.repository.active_corrections(group_id)


class ShortTermMemory:
    """Ephemeral raw chat memory. Never writes back to main dialogue."""

    def __init__(self, maxlen: int = 50):
        self.maxlen = maxlen
        self._store: dict[str, list[str]] = {}

    def append(self, group_id: str, text: str) -> None:
        buf = self._store.setdefault(group_id, [])
        buf.append(text)
        if len(buf) > self.maxlen:
            del buf[: len(buf) - self.maxlen]

    def recent(self, group_id: str, limit: int = 10) -> list[str]:
        return self._store.get(group_id, [])[-limit:]
