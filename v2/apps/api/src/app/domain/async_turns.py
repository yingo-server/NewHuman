"""PRS P3 primitives — turn input storage, worker claim, and terminal states."""

from __future__ import annotations

from app.domain.turn import TurnState

# States in which no further events for a turn may be produced.
TERMINAL_STATES: frozenset[str] = frozenset(
    {
        TurnState.delivered.value,
        TurnState.partial.value,
        TurnState.failed.value,
        TurnState.refused.value,
        TurnState.cancelled.value,
        TurnState.draft.value,
    }
)


def is_terminal(state: str) -> bool:
    return state in TERMINAL_STATES
