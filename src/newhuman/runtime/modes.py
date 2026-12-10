# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""Cheap deterministic mode detector.

This only asks "is this turn a flame or a debate?", never judges personality.
A wrong answer changes the latency/audit path, not safety policy.
"""
from __future__ import annotations

FLAME = ("傻逼", "智障", "滚吧", "滚蛋", "妈的", "操你", "废物", "闭嘴", "去死", "idiot", "stupid")
DEBATE = ("凭什么", "证据", "逻辑", "论证", "反驳", "because", "evidence", "argue")
BANTER = ("哈哈", "笑死", "好梗", "lol", "hhh")

def detect(text: str) -> str:
    t = (text or "").lower()
    if any(x in t for x in FLAME):
        return "flame"
    if any(x in t for x in DEBATE):
        return "debate"
    if any(x in t for x in BANTER):
        return "banter"
    return "normal"

def fast_modes(settings) -> set[str]:
    if not getattr(settings, "fast_path_enabled", False):
        return set()
    allowed = {"flame", "debate", "banter"}
    return {x.strip().lower() for x in str(getattr(settings, "fast_path_modes", "")).split(",")
            if x.strip().lower() in allowed}
