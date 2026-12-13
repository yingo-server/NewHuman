# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
from __future__ import annotations

import time
from collections import deque


class RateLimiter:
    """Sliding window limiter.

    Suppressed messages are still recorded and still feed the next context;
    they simply do not start a turn on their own.
    """

    def __init__(
        self,
        user_window: int = 10,
        user_limit: int = 12,
        user_minute_limit: int = 40,
        group_minute_limit: int = 240,
    ):
        self.user_window = user_window
        self.user_limit = user_limit
        self.user_minute_limit = user_minute_limit
        self.group_minute_limit = group_minute_limit
        self.user_hits: dict[tuple[str, str], deque] = {}
        self.group_hits: dict[str, deque] = {}

    @staticmethod
    def _prune(buf: deque, now: float, window: int) -> None:
        while buf and buf[0] < now - window:
            buf.popleft()

    def allow(self, group_id: str, sender_id: str) -> bool:
        now = time.time()
        # Bound memory: drop empty buffers occasionally.
        if len(self.user_hits) + len(self.group_hits) > 2048:
            for key, buf in list(self.user_hits.items()):
                if not buf or buf[-1] < now - 120:
                    self.user_hits.pop(key, None)
            for gid, buf in list(self.group_hits.items()):
                if not buf or buf[-1] < now - 120:
                    self.group_hits.pop(gid, None)
        ub = self.user_hits.setdefault((group_id, sender_id), deque())
        self._prune(ub, now, 60)
        gb = self.group_hits.setdefault(group_id, deque())
        self._prune(gb, now, 60)

        recent = [t for t in ub if t >= now - self.user_window]
        if len(recent) >= self.user_limit:
            return False
        if len(ub) >= self.user_minute_limit:
            return False
        if len(gb) >= self.group_minute_limit:
            return False

        ub.append(now)
        gb.append(now)
        return True
