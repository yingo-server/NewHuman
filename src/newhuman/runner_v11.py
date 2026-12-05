from __future__ import annotations

from nonebot import on_message
from nonebot.adapters.onebot.v11 import GroupMessageEvent, Message
from nonebot.plugin import PluginMetadata

from newhuman.app import App
from newhuman.protocols.v11 import V11Adapter
from newhuman.settings import Settings

__plugin_meta__ = PluginMetadata(
    name="newhuman",
    description="NewHuman group persona runtime",
    usage="Auto handles group messages",
)

_settings = Settings.from_env()
_app = App(_settings)
_adapter = V11Adapter()
matcher = on_message(priority=10, block=False)


@matcher.handle()
async def handle(event: GroupMessageEvent):
    raw = {
        "params": {
            "group_id": event.group_id,
            "user_id": event.user_id,
            "message": event.get_plaintext(),
        }
    }
    ge = _adapter.normalize(raw)
    ge.mentioned_bot = "at" in event.get_message().extract_plain_text() or "at" in str(event.get_message())
    result = _app.handle_event(ge)
    if result and hasattr(result, "decision"):
        reason = getattr(result, "reason", "")
        print(f"[NewHuman] {result.decision.value} {reason or ''}")
