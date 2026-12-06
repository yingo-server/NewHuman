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
_app = App(_settings)
matcher = on_message(priority=10, block=False)


@matcher.handle()
async def handle(event: GroupMessageEvent):
    text = event.get_plaintext().strip()
    if not text:
        return
    # QQ is an untrusted source: router forces chat_mode and ignores control prefixes.
    _app.handle_text(
        text,
        group_id=str(event.group_id),
        sender_id=str(event.user_id),
        metadata={"protocol": "v11", "mentioned_bot": event.is_tome()},
        source="qq",
    )
