from __future__ import annotations

import asyncio
import os

import botpy
from botpy.message import GroupMessage

from newhuman.app import App
from newhuman.protocols.official import OfficialAdapter
from newhuman.settings import Settings
from newhuman.domain.events import EventKind

settings = Settings.from_env()
app = App(settings)
adapter = OfficialAdapter()

intents = botpy.Intents(public_messages=True)


class NewHumanClient(botpy.Client):
    async def on_ready(self):
        print("[NewHuman] official QQ bot ready")

    async def on_group_at_message_create(self, message: GroupMessage):
        event = adapter.normalize(message)
        if not event.group_id or not event.text:
            return
        event.mentioned_bot = True
        event.metadata["protocol"] = "official"
        event.kind = EventKind.CHAT_MODE
        result = app.handle_event(event)
        final = None
        if result is not None and hasattr(result, "decision"):
            if getattr(result, "decision").value == "PASS":
                final = getattr(result, "final_text", None)
        if final:
            await message.reply(content=final)


client = NewHumanClient(intents=intents)
client.run(
    appid=os.getenv("QQ_APP_ID", ""),
    secret=os.getenv("QQ_APP_SECRET", ""),
)
