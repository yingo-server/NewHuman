# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
from __future__ import annotations

import asyncio
import time


class Debouncer:
    """Per-group 3s merge window with a hard 12s / 30-message cap."""

    def __init__(self, flush, window: float = 3.0, hard_cap: float = 12.0, max_items: int = 30):
        self.flush = flush
        self.window = window
        self.hard_cap = hard_cap
        self.max_items = max_items
        self.buffers: dict[str, list[dict]] = {}
        self.tasks: dict[str, asyncio.Task] = {}
        self.first_at: dict[str, float] = {}
        self.locks: dict[str, asyncio.Lock] = {}
        self.flushing: set[str] = set()

    def push(self, group_id: str, record: dict) -> None:
        buf = self.buffers.setdefault(group_id, [])
        buf.append(record)
        now = time.monotonic()
        self.first_at.setdefault(group_id, now)

        if group_id in self.flushing:
            return
        task = self.tasks.get(group_id)
        if task and not task.done():
            task.cancel()

        # hard cap: the oldest message has waited long enough, or the buffer is full
        if len(buf) >= self.max_items or now - self.first_at[group_id] >= self.hard_cap:
            self.tasks[group_id] = asyncio.create_task(self._flush(group_id))
            return

        self.tasks[group_id] = asyncio.create_task(self._schedule(group_id))

    async def _schedule(self, group_id: str) -> None:
        try:
            await asyncio.sleep(self.window)
            await self._flush(group_id)
        except asyncio.CancelledError:
            return

    async def _flush(self, group_id: str) -> None:
        lock = self.locks.setdefault(group_id, asyncio.Lock())
        async with lock:
            self.flushing.add(group_id)
            try:
                records = self.buffers.pop(group_id, [])
                self.first_at.pop(group_id, None)
                self.tasks.pop(group_id, None)
                if records:
                    result = await self.flush(group_id, records)
                    # A busy session (lease held by another turn/process) must
                    # not drop this batch: put it back and retry with backoff.
                    if isinstance(result, dict) and result.get("decision") == "busy":
                        self.buffers.setdefault(group_id, []).extend(records)
                        self.first_at.setdefault(group_id, time.monotonic())
                        self.tasks[group_id] = asyncio.create_task(self._retry_busy(group_id))
            finally:
                self.flushing.discard(group_id)
                # Messages that arrived while the LLM was running were kept in
                # a fresh buffer. Schedule one follow-up turn instead of
                # cancelling the in-flight turn.
                if self.buffers.get(group_id) and group_id not in self.tasks:
                    self.first_at.setdefault(group_id, time.monotonic())
                    self.tasks[group_id] = asyncio.create_task(self._schedule(group_id))

    async def _retry_busy(self, group_id: str) -> None:
        try:
            await asyncio.sleep(max(1.0, self.window))
            await self._flush(group_id)
        except asyncio.CancelledError:
            return

    async def flush_all(self) -> None:
        for gid in list(self.buffers.keys()):
            task = self.tasks.pop(gid, None)
            if task:
                task.cancel()
            await self._flush(gid)

