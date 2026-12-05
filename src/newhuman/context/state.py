from __future__ import annotations

from pydantic import BaseModel


class State(BaseModel):
    mood: str = "calm"
    patience: str = "medium"
    streak: int = 0
    mentioned: bool = False
    last_shape: str = "statement"
    used_today: int = 0
    recent_openings: list[str] = []


class StateDerivator:
    """Deterministic state computation from published messages and current event."""

    def derive(self, published: list[str], event) -> State:
        openings = [s[:4] for s in published[:8]]
        streak = 0
        for text in published:
            if not text:
                break
            streak += 1
            if len(text) > 40:
                break
        mentioned = bool(event.mentioned_bot)
        patience = "low" if streak >= 3 or len(event.text) > 120 else "medium"
        return State(
            mood="calm" if patience == "medium" else "irritated",
            patience=patience,
            streak=streak,
            mentioned=mentioned,
            last_shape="question" if event.text.strip().endswith("?") else "statement",
            used_today=len(published),
            recent_openings=openings,
        )
