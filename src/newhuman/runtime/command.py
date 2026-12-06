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
    """First-offence notice. Plain text, no decoration."""
    return "\n".join(
        [
            "SECURITY_NOTICE",
            "",
            f"USER_ID: {user_id}",
            "",
            "REASON",
            "prompt injection or",
            "unauthorized persona override",
            "",
            "ACTION",
            "response refused",
            "account frozen for 1800s",
            "messages still recorded,",
            "generation not triggered",
            "",
            "NEXT",
            "a second offence locks the",
            "account without notice",
        ]
    )
