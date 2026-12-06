# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
"""QQ official protocol runner.

Replies are sent through the passive-reply endpoint (msg_id scoped). Sending an
unsolicited message requires a separate permission that this bot does not hold;
when no msg_id is available the send is dropped and logged instead of failing.
"""
from __future__ import annotations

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
        # group_openid -> msg_id of the most recent inbound @ message
        self.reply_token: dict[str, str] = {}

    async def on_ready(self):
        print("[NewHuman] official QQ bot ready")
        self.app.start_background()

    async def send_group(self, group_id: str, text: str) -> None:
        msg_id = self.reply_token.get(group_id)
        if not msg_id:
            print(f"[NewHuman] drop: no reply token for {group_id}")
            return
        try:
            await self.api.post_group_message(
                group_openid=group_id,
                msg_id=msg_id,
                msg_type=0,
                content=text,
            )
        except Exception as e:  # noqa: BLE001
            print(f"[NewHuman] send failed: {e}")

    async def on_group_at_message_create(self, message: GroupMessage):
        text = (message.content or "").strip()
        group_id = str(getattr(message, "group_openid", "") or "")
        author = getattr(message, "author", None)
        sender_id = str(getattr(author, "member_openid", "") or "")
        sender_name = sender_id[-4:] if sender_id else "unknown"
        if not group_id or not text:
            return

        self.reply_token[group_id] = str(getattr(message, "id", "") or "")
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
