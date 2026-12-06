from __future__ import annotations

import os

import botpy
from botpy.message import GroupMessage

from newhuman.app import App
from newhuman.settings import Settings

settings = Settings.from_env()
app = App(settings)

intents = botpy.Intents(public_messages=True)


class NewHumanClient(botpy.Client):
    async def on_ready(self):
        print("[NewHuman] official QQ bot ready")

    async def on_group_at_message_create(self, message: GroupMessage):
        text = (message.content or "").strip()
        group_id = str(getattr(message, "group_openid", "") or "")
        user_id = str(getattr(getattr(message, "author", None), "member_openid", "") or "")
        if not group_id or not text:
            return

        # QQ is an untrusted source: router forces chat_mode and ignores
        # any control prefix such as (sys_edit,passwd-...).
        result = app.handle_text(
            text,
            group_id=group_id,
            sender_id=user_id,
            metadata={"protocol": "official", "mentioned_bot": True},
            source="qq",
        )
        if result is None:
            return
        if hasattr(result, "decision") and getattr(result, "decision").value == "PASS":
            final = getattr(result, "final_text", None)
            if final:
                await message.reply(content=final)


client = NewHumanClient(intents=intents)
client.run(
    appid=os.getenv("QQ_APP_ID", ""),
    secret=os.getenv("QQ_APP_SECRET", ""),
)
