# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
from __future__ import annotations

import asyncio
import os

import botpy
from botpy.message import GroupMessage

from newhuman.app import App
from newhuman.settings import Settings

settings = Settings.from_env()
intents = botpy.Intents(public_messages=True)


class NewHumanClient(botpy.Client):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.app = App(settings, send=self.send_group)

    async def on_ready(self):
        print("[NewHuman] official QQ bot ready")
        self.app.start_background()

    async def send_group(self, group_id: str, text: str) -> None:
        for attempt in (0, 1):
            try:
                await self.api.post_group_message(
                    group_openid=group_id, msg_type=0, content=text
                )
                return
            except Exception as e:  # noqa: BLE001
                if attempt == 1:
                    print(f"[NewHuman] send failed: {e}")
                await asyncio.sleep(0.5)

    async def on_group_at_message_create(self, message: GroupMessage):
        text = (message.content or "").strip()
        group_id = str(getattr(message, "group_openid", "") or "")
        author = getattr(message, "author", None)
        sender_id = str(getattr(author, "member_openid", "") or getattr(author, "id", "") or "")
        sender_name = str(getattr(author, "username", "") or "") or sender_id[-4:]
        if not group_id or not text:
            return
        await self.app.incoming(
            group_id=group_id,
            sender_id=sender_id,
            sender_name=sender_name,
            text=text,
            mentioned=True,
            protocol="qq_official",
        )


client = NewHumanClient(intents=intents)
client.run(appid=os.getenv("QQ_APP_ID", ""), secret=os.getenv("QQ_APP_SECRET", ""))
