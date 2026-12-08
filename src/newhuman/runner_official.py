# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
"""QQ official protocol runner.

One process can host several bots. Each bot gets its own Repo, so a group that
hosts two bots keeps two fully isolated contexts.

Reply mode per bot:

  passive  reply with the msg_id of the @ message that triggered the turn.
           Works without extra permission, but a msg_id expires and allows only
           a handful of replies, so long segmented replies fall back to active.

  active   send without msg_id. Requires the platform's proactive-message
           permission. Used when passive is unavailable or exhausted.
"""
from __future__ import annotations

import os
import logging
import sys
import time

import botpy
from botpy.message import GroupMessage

from newhuman.app import App
from newhuman.service_logging import setup_logging
from newhuman.settings import Settings
from newhuman.store.repo import load_bots, read_bot_secret, safe, upsert_bot

# A msg_id is valid for a short window and allows a limited number of replies.
PASSIVE_TTL_SECONDS = 300
PASSIVE_MAX_REPLIES = 5

log = logging.getLogger("newhuman.runner.official")
settings = Settings.from_env()
intents = botpy.Intents(public_messages=True)


class BotRunner(botpy.Client):
    def __init__(self, bot: dict, **kwargs):
        super().__init__(**kwargs)
        self.bot = bot
        self.bot_id = bot["id"]
        self.app = App(settings, send=self.send_group, bot_id=self.bot_id)
        # group_id -> (msg_id, issued_at, replies_used)
        self.passive: dict[str, tuple[str, float, int]] = {}

    async def on_ready(self):
        log.info("bot_ready bot=%s", self.bot_id)
        self.app.start_background()

    async def send_group(self, group_id: str, text: str) -> None:
        token = self.passive.get(group_id)
        now = time.monotonic()
        active_allowed = bool(self.bot.get("active_message"))

        use_passive = False
        msg_id = ""
        if token:
            msg_id, issued, used = token
            if now - issued < PASSIVE_TTL_SECONDS and used < PASSIVE_MAX_REPLIES:
                use_passive = True

        if not use_passive and not active_allowed:
            # Passive budget exhausted (msg_id expired or its reply quota used up)
            # and proactive messaging is off: the remaining segments are dropped.
            log.warning("passive_budget_spent bot=%s session=%s active_disabled=true", self.bot_id, group_id)
            self.app.repo.add_security_event(group_id, {
                "kind": "send_blocked", "action": "drop",
                "note": "passive budget spent; enable active_message for longer replies",
            })
            return

        try:
            if use_passive:
                await self.api.post_group_message(
                    group_openid=group_id, msg_id=msg_id, msg_type=0, content=text
                )
                self.passive[group_id] = (msg_id, issued, used + 1)
            else:
                await self.api.post_group_message(
                    group_openid=group_id, msg_type=0, content=text
                )
        except Exception as e:  # noqa: BLE001
            log.error("send_failed bot=%s session=%s error=%s", self.bot_id, group_id, e)

    async def on_group_at_message_create(self, message: GroupMessage):
        text = (message.content or "").strip()
        group_id = str(getattr(message, "group_openid", "") or "")
        author = getattr(message, "author", None)
        sender_id = str(getattr(author, "member_openid", "") or "")
        if not group_id or not text:
            return

        self.passive[group_id] = (
            str(getattr(message, "id", "") or ""),
            time.monotonic(),
            0,
        )
        await self.app.incoming(
            group_id=group_id,
            sender_id=sender_id,
            sender_name=sender_id[-4:] if sender_id else "unknown",
            text=text,
            mentioned=True,
            protocol="qq_official",
        )


def bots_from_env() -> list[dict]:
    """Env bot always exists; extra bots come from data/bots.json."""
    registered = [b for b in load_bots(settings.data_root) if b.get("enabled", True)]
    env_bot = {
        "id": os.getenv("NEWHUMAN_BOT_ID", "default"),
        "name": os.getenv("NEWHUMAN_BOT_NAME", "default"),
        "protocol": "qq_official",
        "app_id": os.getenv("QQ_APP_ID", ""),
        "secret_env": "QQ_APP_SECRET",
        "active_message": os.getenv("NEWHUMAN_ACTIVE_MESSAGE", "0") in ("1", "true", "yes"),
        "enabled": True,
    }
    if env_bot["app_id"]:
        upsert_bot(settings.data_root, env_bot)
    seen = {b["id"] for b in registered}
    if env_bot["app_id"] and env_bot["id"] not in seen:
        registered.append(env_bot)
    return registered


def main() -> None:
    setup_logging()
    bots = bots_from_env()
    if not bots:
        log.error("no_bots_configured")
        log.error("hint: set QQ_APP_ID and QQ_APP_SECRET, or add a bot in the console")
        sys.exit(1)
    if len(bots) == 1:
        b = bots[0]
        BotRunner(b, intents=intents).run(
            appid=b["app_id"], secret=read_bot_secret(settings.data_root, b)
        )
        return
    # Several bots in one process: run each client on its own task.
    import asyncio

    async def run_all():
        tasks = []
        for b in bots:
            client = BotRunner(b, intents=intents)
            tasks.append(
                client.start(
                    appid=b["app_id"],
                    secret=read_bot_secret(settings.data_root, b),
                )
            )
        await asyncio.gather(*tasks)

    asyncio.run(run_all())


if __name__ == "__main__":
    main()
