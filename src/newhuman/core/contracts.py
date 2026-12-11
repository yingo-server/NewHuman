# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Session:
    bot_id: str
    session_id: str
    kind: str = "group"
    protocol: str = ""
    note: str = ""
    enabled: bool = True
    created_at: int = 0
    last_active_at: int = 0


@dataclass
class Message:
    id: str
    bot_id: str
    session_id: str
    ts: int
    dir: str
    text: str = ""
    platform_id: str = ""
    status: str = ""
    sender_id: str = ""
    sender_name: str = ""
    media: list[dict[str, Any]] = field(default_factory=list)
    turn_id: str = ""
    kind: str = "chat"


@dataclass
class Turn:
    turn_id: str
    bot_id: str
    session_id: str
    ts: int
    trace_id: str = ""
    source: str = ""
    mode: str = ""
    decision: str = ""
    category: str = ""
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    duration_ms: int = 0
    fast: bool = False
    steps: list[dict[str, Any]] = field(default_factory=list)
