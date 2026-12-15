"""Gate decision normalization and publication segmentation (pure domain)."""

from __future__ import annotations

from typing import Any

from app.domain.turn import GateDecision


def normalize_decision(raw: dict[str, Any] | GateDecision) -> GateDecision:
    """Build a validated GateDecision and apply RFC-0001 normalization.

    ``normal + one_off + replace`` downgrades to ``pass`` while preserving the
    original ``final_text``.  A `systemic` decision lacking memo text is a
    protocol violation and raises.
    """
    if isinstance(raw, GateDecision):
        decision = raw
    else:
        decision = GateDecision.model_validate(raw or {})
    if (
        decision.decision == "replace"
        and decision.category == "normal"
        and decision.recurrence == "one_off"
    ):
        decision = GateDecision(
            **{
                **decision.model_dump(),
                "decision": "pass",
                "reason": "normal one-off: keep original",
            }
        )
    return decision


def segments(text: str, max_segments: int = 3) -> list[str]:
    """Simple deterministic segmentation into at most ``max_segments`` parts."""
    value = (text or "").strip()
    if not value:
        return []
    # Explicit newline boundaries always define segments, even for short text.
    if "\n" in value:
        lines = [b.strip() for b in value.split("\n") if b.strip()]
        if lines:
            if len(lines) <= max_segments:
                return lines
            per = (len(lines) + max_segments - 1) // max_segments
            return ["\n".join(lines[i : i + per]) for i in range(0, len(lines), per)][:max_segments]
    if len(value) <= 80:
        return [value]

    blocks = [b.strip() for b in value.split("\n") if b.strip()]
    if len(blocks) == 1:
        parts: list[str] = []
        buf = ""
        for ch in value:
            buf += ch
            if ch in "。！？!?;；" and len(buf) >= 12:
                parts.append(buf.strip())
                buf = ""
        if buf.strip():
            parts.append(buf.strip())
        blocks = parts or [value]

    if len(blocks) <= max_segments:
        return blocks

    grouped: list[str] = []
    per = (len(blocks) + max_segments - 1) // max_segments
    for idx in range(0, len(blocks), per):
        grouped.append("\n".join(blocks[idx : idx + per]))
    return grouped[:max_segments]
