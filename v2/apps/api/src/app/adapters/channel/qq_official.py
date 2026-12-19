"""QQ official bot channel: outbound OpenAPI v2 delivery, passive-reply aware.

Passive replies reuse the ``msg_id`` of an inbound @-mention (stored in
``passive_tokens`` by the inbound endpoint).  A msg_id allows 5 replies within
1 hour; when no window is available and ``qq_active_message`` is off, the send
is refused with a permanent error instead of looping retries.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

import httpx

from app.adapters.db.models import PassiveTokenModel
from app.core.logging import get_logger

log = get_logger("channel.qq")

TOKEN_URL = "https://bots.qq.com/app/getAppAccessToken"
API_BASE = "https://api.sgroup.qq.com"
PASSIVE_TTL_SECONDS = 3600
PASSIVE_MAX_REPLIES = 5

_token_cache: dict[str, tuple[str, float]] = {}


class QQOfficialError(RuntimeError):
    """Recognizable QQ official API failure (sanitized into event codes)."""

    def __init__(self, message: str, *, retryable: bool = True, code: str = "") -> None:
        super().__init__(message)
        self.retryable = retryable
        self.code = code


class QQOfficialChannelAdapter:
    def __init__(
        self,
        app_id: str,
        app_secret: str,
        session: Any,
        *,
        active_message: bool = False,
        timeout: float = 10.0,
        api_base: str = API_BASE,
        token_url: str = TOKEN_URL,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.app_id = app_id
        self.app_secret = app_secret
        self.session = session
        self.active_message = active_message
        self.timeout = timeout
        self.api_base = api_base.rstrip("/")
        self.token_url = token_url
        self._client = client

    async def _post(
        self, url: str, *, json: dict[str, Any], headers: dict[str, str]
    ) -> httpx.Response:
        if self._client is not None:
            return await self._client.post(url, json=json, headers=headers)
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            return await client.post(url, json=json, headers=headers)

    async def _access_token(self) -> str:
        if not self.app_id or not self.app_secret:
            raise QQOfficialError(
                "QQ app_id/app_secret are not configured", retryable=False, code="not_configured"
            )
        cached = _token_cache.get(self.app_id)
        now = time.monotonic()
        if cached and cached[1] > now + 30:
            return cached[0]
        try:
            response = await self._post(
                self.token_url,
                json={"appId": self.app_id, "clientSecret": self.app_secret},
                headers={"Content-Type": "application/json"},
            )
        except httpx.TimeoutException as exc:
            raise QQOfficialError(
                "QQ token request timed out", retryable=True, code="timeout"
            ) from exc
        except httpx.HTTPError as exc:
            raise QQOfficialError(
                "QQ token request failed", retryable=True, code="transport"
            ) from exc
        if not 200 <= response.status_code < 300:
            retryable = response.status_code == 429 or response.status_code >= 500
            raise QQOfficialError(
                f"QQ token endpoint returned {response.status_code}",
                retryable=retryable,
                code=f"token_http_{response.status_code}",
            )
        try:
            data = response.json()
        except ValueError as exc:
            raise QQOfficialError(
                "QQ token response was not JSON", retryable=True, code="bad_token_json"
            ) from exc
        token = str(data.get("access_token") or "")
        if not token:
            raise QQOfficialError(
                "QQ token response missing access_token", retryable=False, code="no_token"
            )
        try:
            expires_in = int(data.get("expires_in") or 7200)
        except (TypeError, ValueError):
            expires_in = 7200
        _token_cache[self.app_id] = (token, now + max(60, expires_in))
        return token

    async def send(self, session_id: str, text: str, *, kind: str = "group") -> None:
        row = await self.session.get(PassiveTokenModel, session_id)
        now = datetime.now(UTC)
        use_passive = False
        seq = 1
        if row is not None:
            issued = row.issued_at
            if issued.tzinfo is None:
                issued = issued.replace(tzinfo=UTC)
            fresh = (now - issued).total_seconds() < PASSIVE_TTL_SECONDS
            if fresh and row.replies_used < PASSIVE_MAX_REPLIES:
                use_passive = True
                seq = row.replies_used + 1
        if not use_passive and not self.active_message:
            raise QQOfficialError(
                "no passive reply window; @ the bot in the group or enable active messaging",
                retryable=False,
                code="passive_window_unavailable",
            )
        path = (
            f"/v2/groups/{session_id}/messages"
            if kind == "group"
            else f"/v2/users/{session_id}/messages"
        )
        payload: dict[str, Any] = {"content": text, "msg_type": 0}
        if use_passive and row is not None:
            payload["msg_id"] = row.msg_id
            payload["msg_seq"] = seq

        for attempt in (1, 2):
            token = await self._access_token()
            headers = {"Authorization": f"QQBot {token}", "Content-Type": "application/json"}
            try:
                response = await self._post(self.api_base + path, json=payload, headers=headers)
            except httpx.TimeoutException as exc:
                raise QQOfficialError(
                    "QQ message request timed out", retryable=True, code="timeout"
                ) from exc
            except httpx.HTTPError as exc:
                raise QQOfficialError(
                    "QQ message request failed", retryable=True, code="transport"
                ) from exc
            if response.status_code == 401 and attempt == 1:
                # Access token expired or revoked: refresh once and retry.
                _token_cache.pop(self.app_id, None)
                continue
            if 200 <= response.status_code < 300:
                if use_passive and row is not None:
                    row.replies_used = seq
                    await self.session.flush()
                return
            retryable = response.status_code == 429 or response.status_code >= 500
            raise QQOfficialError(
                f"QQ official API returned {response.status_code}",
                retryable=retryable,
                code=f"http_{response.status_code}",
            )
        raise QQOfficialError(
            "QQ official API unauthorized after refresh", retryable=True, code="http_401"
        )
