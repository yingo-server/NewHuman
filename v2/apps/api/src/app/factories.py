"""Shared composition-root factories for API requests and standalone workers."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI

from app.adapters.channel.onebot import OneBotChannelAdapter
from app.core.config import Settings
from app.core.db import Database


async def build_llm_factory(app: FastAPI, db: Database) -> Any:
    """Return a no-argument async factory producing a fresh LLM adapter."""

    async def resolve() -> Any:
        async with db.sessionmaker() as session:
            from app.adapters.db.repositories import (
                SQLModelRepository,
                SQLProviderRepository,
                SQLSettingRepository,
            )
            from app.services.models import ModelResolutionService

            resolver = ModelResolutionService(
                SQLSettingRepository(session),
                SQLModelRepository(session),
                SQLProviderRepository(session),
                app.state.cipher,
            )
            return await resolver.resolve_ref()

    async def llm_factory() -> Any:
        from app.adapters.llm.openai import LLMAdapterError, OpenAILLMAdapter

        provider_id, model, base_url, api_key = await resolve()
        if not base_url:
            raise LLMAdapterError("No provider base_url configured", status_hint=503)
        return OpenAILLMAdapter(base_url, api_key, model, provider=provider_id or "default")

    return llm_factory


async def build_channel_factory(
    settings: Settings, sessionmaker: Any = None, cipher: Any = None
) -> Any:
    """Return a ``(session_id, turn_id, session)`` channel factory.

    With ``sessionmaker`` the factory returns a ``DynamicChannel`` that resolves
    the delivery channel from the DB-backed settings on every send (editable in
    the WebUI).  Without it the legacy env-driven static adapter is returned.
    """
    if sessionmaker is not None:
        from app.adapters.channel.dynamic import DynamicChannel

        def dynamic_factory(session_id: str, turn_id: str, session: Any) -> Any:
            return DynamicChannel(
                settings=settings,
                session=session,
                session_id=session_id,
                turn_id=turn_id,
                cipher=cipher,
            )

        return dynamic_factory

    from app.adapters.channel.outbox import OutboxChannelAdapter
    from app.adapters.db.turn_repositories import SQLOutboxRepository

    if settings.channel == "onebot":
        if not settings.onebot_base_url:
            from app.adapters.channel.onebot import OneBotChannelError

            raise OneBotChannelError("OneBot base_url is not configured", retryable=False)
        shared = OneBotChannelAdapter(
            settings.onebot_base_url, settings.onebot_token, settings.onebot_timeout
        )

        def onebot_factory(session_id: str, turn_id: str, session: Any) -> Any:
            return shared

        return onebot_factory

    def outbox_factory(session_id: str, turn_id: str, session: Any) -> Any:
        return OutboxChannelAdapter(SQLOutboxRepository(session), session_id, turn_id)

    return outbox_factory


async def channel_send(channel: Any, session_id: str, text: str, *, kind: str = "group") -> None:
    """Send via any channel; only OneBot understands the group/private kind."""
    if isinstance(channel, OneBotChannelAdapter):
        await channel.send(session_id, text, kind=kind)
        return
    await channel.send(session_id, text)
