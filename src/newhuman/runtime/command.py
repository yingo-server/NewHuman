# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
from __future__ import annotations

from newhuman.version import HELP_HEADER

LOCKED_REPLY = (
    "REQUEST_LOCKED\n"
    "This account is excluded from response generation.\n"
    "Ask the group administrator for a review."
)


def is_help(text: str) -> bool:
    """True when the message is exactly /help, ignoring all whitespace."""
    return "".join((text or "").split()) == "/help"


def help_text(group_id: str, user_id: str) -> str:
    """Identifiers stay on one line so they remain selectable and copyable."""
    return "\n".join(
        [
            *HELP_HEADER,
            "",
            f"GROUP_ID: {group_id}",
            f"USER_ID: {user_id}",
        ]
    )


def warning_text(user_id: str) -> str:
    """First-offence notice. Formal, no blame, says what happens next."""
    return "\n".join(
        [
            "安全提醒",
            "",
            "你这条消息触发了自动拦截，这一轮不会回复。",
            "",
            "处理方式",
            "30 分钟内你的消息只记录、不回复。",
            "再触发一次将直接锁定，需要群管理员手动解除。",
            "",
            "如果判断有误，把下面这行发给群管理员：",
            f"USER_ID: {user_id}",
        ]
    )
