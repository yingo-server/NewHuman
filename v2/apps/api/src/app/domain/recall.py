"""Scene recall helpers for the PRS turn pipeline (I1 Scene 补全).

The recall port itself is defined in :mod:`app.ports.generation` (see
``RecallPort``); this module holds the pure domain helpers that build the
``own`` portion of a scene: genuinely published historical statements by the
bot in a session.
"""

from __future__ import annotations

from typing import Any


def published_own(entries: list[Any], *, limit: int = 10) -> list[str]:
    """Return the most recent ``limit`` published, non-drill member lines.

    ``entries`` are dialogue entries ordered oldest-first (the dialogue
    repository contract).  Only ``role == "member"``, ``published is True``
    and ``drill is False`` entries qualify (I12) — the same lines that are
    eligible for persona style sampling.
    """
    picked: list[str] = []
    for entry in reversed(entries):
        role = getattr(entry, "role", None)
        if role != "member":
            continue
        if not getattr(entry, "published", False):
            continue
        if getattr(entry, "drill", False):
            continue
        text = (getattr(entry, "text", "") or "").strip()
        if text:
            picked.append(text)
            if len(picked) >= limit:
                break
    picked.reverse()
    return picked
