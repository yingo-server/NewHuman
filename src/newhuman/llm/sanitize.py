from __future__ import annotations

import re

_THINK_BLOCK = re.compile(r"<think\b.*?</think>", re.S | re.I)
_THINK_OPEN = re.compile(r"<think\b.*", re.S | re.I)

_REASONING_PREFIX = re.compile(
    r"^\s*(?:thinking\s*process|思考过程|reasoning|chain\s*of\s*thought)\s*[:：]?",
    re.I,
)

_BULLET_STEP = re.compile(r"^\s*(?:\d+\s*[.)、]|[-*•])\s*", re.M)

_FINAL_MARKER = re.compile(
    r"(?:^|\n)\s*(?:final\s*answer|answer|最终答案|回答|结论)\s*[:：]\s*",
    re.I,
)


def strip_reasoning(text: str) -> str:
    """Remove leaked chain-of-thought from a model reply.

    Returns an empty string when nothing usable remains, so callers can fall back.
    """
    if not text:
        return ""

    out = _THINK_BLOCK.sub("", text)
    out = _THINK_OPEN.sub("", out)

    marker = _FINAL_MARKER.search(out)
    if marker:
        out = out[marker.end() :]

    stripped = out.strip()
    if _REASONING_PREFIX.match(stripped):
        # Reasoning plan leaked into content. Keep only a trailing line that
        # looks like a real reply, otherwise discard.
        lines = [ln for ln in stripped.splitlines() if ln.strip()]
        tail = lines[-1].strip() if lines else ""
        tail = _BULLET_STEP.sub("", tail).strip()
        out = tail if tail and not _BULLET_STEP.match(lines[-1]) else ""
    return out.strip()


def has_reasoning_leak(text: str) -> bool:
    if not text:
        return False
    if "<think" in text.lower():
        return True
    return bool(_REASONING_PREFIX.match(text.strip()))
