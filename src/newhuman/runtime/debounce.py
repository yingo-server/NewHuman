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

    def push(self, group_id: str, record: dict) -> None:
        buf = self.buffers.setdefault(group_id, [])
        buf.append(record)
        self.first_at.setdefault(group_id, time.monotonic())

        task = self.tasks.get(group_id)
        if task and not task.done():
            task.cancel()
        self.tasks[group_id] = asyncio.create_task(self._schedule(group_id))

        if len(buf) >= self.max_items:
            self.tasks[group_id].cancel()
            self.tasks[group_id] = asyncio.create_task(self._flush(group_id))

    async def _schedule(self, group_id: str) -> None:
        try:
            await asyncio.sleep(self.window)
            started = self.first_at.get(group_id, time.monotonic())
            if time.monotonic() - started < self.hard_cap:
                await self._flush(group_id)
            else:
                await self._flush(group_id)
        except asyncio.CancelledError:
            return

    async def _flush(self, group_id: str) -> None:
        records = self.buffers.pop(group_id, [])
        self.first_at.pop(group_id, None)
        self.tasks.pop(group_id, None)
        if records:
            await self.flush(group_id, records)

    async def flush_all(self) -> None:
        for gid in list(self.buffers.keys()):
            task = self.tasks.pop(gid, None)
            if task:
                task.cancel()
            await self._flush(gid)

    def pending(self, group_id: str) -> int:
        return len(self.buffers.get(group_id, []))
