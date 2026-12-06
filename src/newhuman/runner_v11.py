# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
from __future__ import annotations

from nonebot import on_message
from nonebot.adapters.onebot.v11 import GroupMessageEvent
from nonebot.plugin import PluginMetadata

from newhuman.app import App
from newhuman.settings import Settings

__plugin_meta__ = PluginMetadata(
    name="newhuman",
    description="NewHuman group persona runtime",
    usage="Auto handles group messages",
)

_settings = Settings.from_env()
_app: App | None = None


def get_app() -> App:
    global _app
    if _app is None:
        from nonebot import get_bot

        async def send(group_id: str, text: str) -> None:
            bot = get_bot()
            await bot.send_group_msg(group_id=int(group_id), message=text)

        _app = App(_settings, send=send)
    return _app


matcher = on_message(priority=10, block=False)


@matcher.handle()
async def handle(event: GroupMessageEvent):
    text = event.get_plaintext().strip()
    if not text:
        return
    app = get_app()
    if app._stats_task is None:
        app.start_background()
    sender_name = getattr(event, "sender", None)
    name = (getattr(sender_name, "card", "") or getattr(sender_name, "nickname", "")) if sender_name else ""
    await app.incoming(
        group_id=str(event.group_id),
        sender_id=str(event.user_id),
        sender_name=name or str(event.user_id)[-4:],
        text=text,
        mentioned=event.is_tome(),
        protocol="onebot_v11",
    )
