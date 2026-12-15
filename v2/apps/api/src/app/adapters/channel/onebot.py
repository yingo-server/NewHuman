"""OneBot v11 HTTP channel adapter (real outbound delivery).

A recognizable ``OneBotChannelError`` is raised on transport failure, timeout
or any non-2xx response.  Errors are classified as retryable so the outbox
dispatcher can apply backoff instead of losing a publication (P5).
"""

from __future__ import annotations

from typing import Any

import httpx

from app.core.config import Settings


class OneBotChannelError(RuntimeError):
    """Recognizable OneBot transport/upstream failure."""

    def __init__(self, message: str, *, retryable: bool = True) -> None:
        super().__init__(message)
        self.retryable = retryable


class OneBotChannelAdapter:
    def __init__(
        self,
        base_url: str,
        token: str = "",
        timeout: float = 10.0,
        *,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if not base_url:
            raise OneBotChannelError("OneBot base_url is not configured", retryable=False)
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self._client = client

    async def send(self, session: str, text: str, *, kind: str = "group") -> None:
        if kind not in {"group", "private"}:
            raise OneBotChannelError(f"unknown OneBot message kind: {kind}", retryable=False)
        target_field = "group_id" if kind == "group" else "user_id"
        url = f"{self.base_url}/send_{kind}_msg"
        payload: dict[str, Any] = {target_field: session, "message": text}
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        try:
            if self._client is not None:
                response = await self._client.post(url, json=payload, headers=headers)
            else:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise OneBotChannelError(f"OneBot timeout: {exc}", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise OneBotChannelError(f"OneBot transport error: {exc}", retryable=True) from exc
        if not 200 <= response.status_code < 300:
            # 4xx (except 429) means the request is invalid: retrying the same
            # payload would repeat the error forever.
            retryable = response.status_code == 429 or response.status_code >= 500
            raise OneBotChannelError(
                f"OneBot upstream error {response.status_code}: {response.text[:200]}",
                retryable=retryable,
            )


def build_channel(settings: Settings, session: Any, session_id: str = "") -> Any:
    """Select a channel adapter from settings; shared by API and worker."""
    if settings.channel == "onebot":
        if not settings.onebot_base_url:
            raise OneBotChannelError("OneBot base_url is not configured", retryable=False)
        return OneBotChannelAdapter(
            settings.onebot_base_url, settings.onebot_token, settings.onebot_timeout
        )
    from app.adapters.channel.outbox import OutboxChannelAdapter
    from app.adapters.db.turn_repositories import SQLOutboxRepository

    return OutboxChannelAdapter(SQLOutboxRepository(session), session_id, "")
