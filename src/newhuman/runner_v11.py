# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
"""OneBot v11 runner.

Unlike the official QQ protocol, OneBot delivers every group message, so this
is the path to choose when the bot must follow a conversation rather than only
answer mentions.

Multiple bots are supported: each bot from bots.json with `protocol` of
`onebot_v11` gets its own App instance, and every App keeps its own storage
under `data/bots/<bot_id>/`. Messages are routed by the sending account.
"""
from __future__ import annotations

import asyncio

from nonebot import get_bots, on_message
from nonebot.adapters.onebot.v11 import GroupMessageEvent, PrivateMessageEvent
from nonebot.plugin import PluginMetadata

from newhuman.app import App
from newhuman.runtime.gateway import Gateway, InboundEvent
from newhuman.runtime.media import label_for
from newhuman.settings import Settings
from newhuman.store.repo import load_bots

__plugin_meta__ = PluginMetadata(
    name="newhuman",
    description="NewHuman group persona runtime (OneBot v11)",
    usage="Auto handles group messages",
)

_settings = Settings.from_env()
_apps: dict[str, App] = {}
_lock = asyncio.Lock()


def _onebot_bots() -> list[dict]:
    """Registered bots that speak OneBot, or a single default if none."""
    bots = [b for b in load_bots(_settings.data_root)
            if b.get("enabled", True)
            and (b.get("protocol") or "").lower() in {"onebot_v11", "onebot", "v11"}]
    return bots


async def _send_for(bot_id: str, group_id: str, text: str) -> None:
    """Send through the OneBot connection matching this bot's account."""
    bot = next((b for b in _onebot_bots() if b.get("id") == bot_id), {})
    account = str(bot.get("app_id") or bot.get("self_id") or "")
    candidates = list(get_bots().values())
    for conn in candidates:
        if account and str(getattr(conn, "self_id", "")) != account:
            continue
        if str(group_id).startswith("dm_"):
            await conn.send_private_msg(user_id=int(str(group_id)[3:]), message=text)
        else:
            await conn.send_group_msg(group_id=int(group_id), message=text)
        return
    raise RuntimeError(f"no OneBot connection available for bot {bot_id}")


async def _app_for(bot_id: str) -> App:
    async with _lock:
        app = _apps.get(bot_id)
        if app is not None:
            return app
        app = App(
            _settings,
            bot_id=bot_id,
            send=lambda gid, text, _b=bot_id: _send_for(_b, gid, text),
        )
        app.start_background()
        _apps[bot_id] = app
        return app


def _resolve_bot_id(event: GroupMessageEvent) -> str:
    """Map a OneBot event to a registered bot id.

    OneBot does not surface the receiving account in the event, so when only one
    OneBot bot is registered we use it; otherwise we match on self_id.
    """
    bots = _onebot_bots()
    if len(bots) == 1:
        return bots[0]["id"]
    self_id = str(getattr(event, "self_id", "") or "")
    for bot in bots:
        if str(bot.get("app_id") or bot.get("self_id") or "") == self_id:
            return bot["id"]
    return (bots[0]["id"] if bots else "default")


matcher = on_message(priority=10, block=False)


@matcher.handle()
async def handle(event: GroupMessageEvent):
    text = event.get_plaintext().strip()
    media = Gateway.onebot_media(event)
    if not text and not media:
        return

    bot_id = _resolve_bot_id(event)
    app = await _app_for(bot_id)

    sender = getattr(event, "sender", None)
    name = ""
    if sender is not None:
        name = getattr(sender, "card", "") or getattr(sender, "nickname", "")
    user_id = str(event.user_id)

    await Gateway.ingest(app, InboundEvent(
        bot_id=bot_id, group_id=str(event.group_id), sender_id=user_id,
        sender_name=name or user_id[-4:], text=text or label_for(media),
        media=media, mentioned=event.is_tome(), protocol="onebot_v11",
        external_id=str(getattr(event, "message_id", "") or ""),
    ))


@matcher.handle()
async def handle_private(event: PrivateMessageEvent):
    text = event.get_plaintext().strip()
    media = Gateway.onebot_media(event)
    if not text and not media:
        return
    bot_id = _resolve_bot_id(event)  # type: ignore[arg-type]
    app = await _app_for(bot_id)
    sender = getattr(event, "sender", None)
    name = getattr(sender, "nickname", "") if sender else ""
    user_id = str(event.user_id)
    await Gateway.ingest(app, InboundEvent(
        bot_id=bot_id, group_id="dm_" + user_id, sender_id=user_id,
        sender_name=name or user_id[-4:], text=text or label_for(media),
        media=media, mentioned=True, protocol="onebot_v11_private",
        external_id=str(getattr(event, "message_id", "") or ""),
    ))
