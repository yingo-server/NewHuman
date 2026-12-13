# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
from __future__ import annotations

import asyncio
import time

from newhuman.llm.client import LLMClient
from newhuman.post.gate import PostGate
from newhuman.runtime.command import LOCKED_REPLY, help_text, is_help, warning_text
from newhuman.runtime.debounce import Debouncer
from newhuman.runtime.pipeline import Pipeline
from newhuman.runtime.media import label_for
from newhuman.runtime.ratelimit import RateLimiter
from newhuman.settings import Settings
from newhuman.store.repo import Repo, now_ts


class App:
    """Composition root: ingress, debounce, pipeline, stats."""

    def __init__(self, settings: Settings, send=None, bot_id: str = "default"):
        self.settings = settings
        self.bot_id = bot_id
        self.repo = Repo(settings.data_root, bot_id)
        self.repo.record_boot()
        self.client = LLMClient(settings)
        self.post = PostGate(self.client, settings)
        self.sender = send
        self.pipeline = Pipeline(self.repo, self.client, self.post, settings,
                                 self._send, self.warn_injection)
        self.pipeline.on_change = self.changed
        self.limiter = RateLimiter(
            user_window=settings.rate_user_window,
            user_limit=settings.rate_user_limit,
            user_minute_limit=settings.rate_user_minute,
            group_minute_limit=settings.rate_group_minute,
        )

        async def flush(gid: str, records: list[dict]):
            result = await self.pipeline.run_chat(gid, records, publish=True)
            self.changed(gid)
            return result

        self.debouncer = Debouncer(flush, window=settings.debounce_seconds)
        self._stats_task: asyncio.Task | None = None
        self.on_change = None  # optional callback(group_id) for live UI updates

    async def warn_injection(self, group_id: str, sender_id: str, reason: str) -> None:
        """Publish the security notice in place of the reply that was withheld."""
        self.repo.set_filtered(group_id, sender_id, now_ts() + 1800, "temp")
        self.repo.add_security_event(group_id, {
            "sender_id": sender_id, "kind": "injection", "action": "warn_30m",
            "note": reason,
        })
        await self._send(group_id, warning_text(sender_id))
        self.changed(group_id)

    def changed(self, group_id: str) -> None:
        if self.on_change is None:
            return
        try:
            self.on_change(group_id)
        except Exception:
            pass

    # ---------------- outbound ----------------
    async def _send(self, group_id: str, text: str) -> None:
        if self.sender is None:
            return
        result = self.sender(group_id, text)
        if asyncio.iscoroutine(result):
            await result

    # ---------------- ingress ----------------
    async def incoming(
        self,
        group_id: str,
        sender_id: str,
        sender_name: str,
        text: str,
        mentioned: bool = False,
        protocol: str = "qq",
        media: list[dict] | None = None,
        respond: bool = True,
        external_id: str = "",
    ) -> dict | None:
        if external_id:
            try:
                from newhuman.infra.db import claim
                if not claim(self.settings.data_root, f"{protocol}:{self.bot_id}", external_id):
                    return {"duplicate": True, "external_id": external_id}
            except Exception:
                pass
        await asyncio.to_thread(self.repo.ensure_group, group_id, protocol)
        media = media or []
        text = (text or "").strip()
        if not text and not media:
            return None
        text = text or label_for(media)

        # command layer: before debounce, never enters any context
        if is_help(text) and not media:
            body = help_text(group_id, sender_id)
            await asyncio.to_thread(self.repo.add_in, group_id, None, sender_id, sender_name, text)
            await asyncio.to_thread(self.repo.add_out, group_id, None, "sent", "command", [], body, None)
            await asyncio.to_thread(self.repo.add_stats, group_id, 1, 1, None)
            await self._send(group_id, body)
            self.changed(group_id)
            return {"command": "help"}

        if self.pipeline.locked_reply_needed(group_id, sender_id):
            await asyncio.to_thread(self.repo.add_in, group_id, None, sender_id, sender_name, text, rate_limited=True, media=media)
            await asyncio.to_thread(self.repo.add_stats, group_id, 1, 0, None)
            if mentioned:
                await asyncio.to_thread(self.repo.add_out, group_id, None, "sent", "command", [], LOCKED_REPLY, None)
                await self._send(group_id, LOCKED_REPLY)
            self.changed(group_id)
            return {"locked": True}

        allowed = self.limiter.allow(group_id, sender_id)
        record = await asyncio.to_thread(
            self.repo.add_in, group_id, None, sender_id, sender_name, text,
            rate_limited=not allowed, media=media)
        await asyncio.to_thread(self.repo.add_stats, group_id, 1, 0, None)

        if not respond:
            if self.settings.memory_mode not in {"off", "window"}:
                asyncio.create_task(self.pipeline._index(group_id, record["id"], text, "chat"))
            return {"recorded": True, "message_id": record["id"]}

        if not allowed:
            await asyncio.to_thread(self.repo.add_security_event, group_id, {
                "sender_id": sender_id, "kind": "rate_limited",
                "action": "suppress", "turn_id": None,
                "note": "trigger suppressed, kept in context",
            })
            return {"suppressed": True, "message_id": record["id"]}

        self.debouncer.push(group_id, record)
        # best-effort indexing; does not block the reply path
        if self.settings.memory_mode not in {"off", "window"}:
            asyncio.create_task(
                self.pipeline._index(group_id, record["id"], text, "chat")
            )
        return {"queued": True, "message_id": record["id"]}

    # ---------------- web ----------------
    async def web_turn(self, group_id: str, text: str, mode: str = "chat", emit=None) -> dict:
        """Web-side turn. Never publishes to QQ, but always joins the shared context."""
        await asyncio.to_thread(self.repo.ensure_group, group_id, "web")
        if mode == "edit":
            return await self.pipeline.run_edit(group_id, text, emit=emit)

        # The drill message enters the main dialogue so the next turn, from any
        # source, sees it. Only the outbound publish is suppressed.
        await asyncio.to_thread(self.repo.append_dialogue, group_id, "operator", f"[演练] {text}")

        record = {
            "id": f"web_{int(time.time() * 1000)}",
            "sender_id": "web",
            "sender_name": "演练",
            "raw_text": text,
            "ts": now_ts(),
        }
        if self.settings.memory_mode not in {"off", "window"}:
            asyncio.create_task(
                self.pipeline._index(group_id, record["id"], text, "chat")
            )
        result = await self.pipeline.run_chat(group_id, [record], emit=emit,
                                             publish=False, record=False)

        final = result.get("final_text") or ""
        if final:
            self.repo.append_dialogue(group_id, "assistant", f"[演练] {final}")
        return result

    # ---------------- memos ----------------
    def approve_memo(self, group_id: str, memo_id: str, suggested: str) -> dict | None:
        memo = self.repo.resolve_memo(group_id, memo_id, "approved", suggested)
        if not memo:
            return None
        self.repo.append_dialogue(group_id, "system", suggested, memo_id=memo_id)
        return memo

    def reject_memo(self, group_id: str, memo_id: str) -> dict | None:
        return self.repo.resolve_memo(group_id, memo_id, "rejected")

    # ---------------- background ----------------
    def start_background(self) -> None:
        if self._stats_task and not self._stats_task.done():
            return
        self._stats_task = asyncio.create_task(self._stats_loop())

    async def _stats_loop(self) -> None:
        while True:
            try:
                await asyncio.sleep(300)
                self.repo.flush_global_stats()
            except asyncio.CancelledError:
                return
            except Exception:
                continue

    async def shutdown(self) -> None:
        if self._stats_task:
            self._stats_task.cancel()
        await self.debouncer.flush_all()
        tasks = list(getattr(self.pipeline, "_audit_tasks", set()))
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        for gid in list(self.debouncer.buffers.keys()):
            self.changed(gid)
        self.repo.flush_global_stats()
