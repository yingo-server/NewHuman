# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
from __future__ import annotations

import contextvars
import uuid

_trace: contextvars.ContextVar[str] = contextvars.ContextVar("newhuman_trace", default="")

def new_id() -> str:
    return uuid.uuid4().hex[:16]

def set_trace(value: str = "") -> str:
    tid = value or new_id()
    _trace.set(tid)
    return tid

def current() -> str:
    return _trace.get() or ""
