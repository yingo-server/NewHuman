"""Ports for media metadata storage and (optional) byte fetching (RFC-0002)."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class MediaStore(Protocol):
    async def add(self, data: dict[str, Any]) -> dict[str, Any]: ...

    async def list(
        self, session_id: str, kind: str | None = None, limit: int = 50, offset: int = 0
    ) -> tuple[list[dict[str, Any]], int]: ...

    async def get(self, asset_id: str) -> dict[str, Any] | None: ...

    async def attach_to_message(self, asset_id: str, message_id: str) -> dict[str, Any] | None: ...


@runtime_checkable
class MediaFetcher(Protocol):
    """Optional port — fetching is deliberately outside the registration path."""

    async def fetch(self, url: str) -> bytes: ...
