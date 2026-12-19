"""Runtime-resolved outbound channel: reads delivery config from DB settings.

The channel selection (outbox / onebot / qq_official) and its credentials live
in the ``settings`` table (editable in the WebUI).  Legacy env-based Settings
values are only used as a fallback when a key has never been stored in the DB.
"""

from __future__ import annotations

from typing import Any

from app.adapters.channel.onebot import OneBotChannelAdapter
from app.adapters.channel.outbox import OutboxChannelAdapter
from app.adapters.channel.qq_official import QQOfficialChannelAdapter
from app.adapters.db.repositories import SQLSettingRepository
from app.adapters.db.turn_repositories import SQLOutboxRepository
from app.services.settings import load_runtime_settings

_ENV_FALLBACK_KEYS = (
    "channel",
    "onebot_base_url",
    "onebot_token",
    "onebot_timeout",
    "qq_app_id",
    "qq_app_secret",
    "qq_active_message",
)


class DynamicChannel:
    """Channel chosen per send from the DB-backed runtime settings."""

    def __init__(
        self,
        *,
        settings: Any,
        session: Any,
        session_id: str,
        turn_id: str,
        cipher: Any = None,
    ) -> None:
        self._settings = settings
        self._session = session
        self._session_id = session_id
        self._turn_id = turn_id
        self._cipher = cipher

    async def _config(self) -> dict[str, Any]:
        repo = SQLSettingRepository(self._session)
        stored = await repo.get_all()
        raw = await load_runtime_settings(repo, self._cipher)
        for key in _ENV_FALLBACK_KEYS:
            if key not in stored and self._settings is not None:
                fallback = getattr(self._settings, key, None)
                if fallback is not None:
                    raw[key] = fallback
        return raw

    async def send(self, session: str, text: str, *, kind: str = "group") -> None:
        config = await self._config()
        channel = str(config.get("channel") or "outbox")
        if channel == "onebot":
            onebot_adapter = OneBotChannelAdapter(
                str(config.get("onebot_base_url") or ""),
                str(config.get("onebot_token") or ""),
                float(config.get("onebot_timeout") or 10),
            )
            await onebot_adapter.send(session, text, kind=kind)
            return
        if channel == "qq_official":
            qq_adapter = QQOfficialChannelAdapter(
                str(config.get("qq_app_id") or ""),
                str(config.get("qq_app_secret") or ""),
                self._session,
                active_message=bool(config.get("qq_active_message")),
            )
            await qq_adapter.send(session, text, kind=kind)
            return
        outbox = OutboxChannelAdapter(SQLOutboxRepository(self._session), session, self._turn_id)
        await outbox.send(session, text)
