"""Pure turn value objects: state machine, gate decision, delivery, events.

No IO dependencies — only the standard library and pydantic models.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class TurnState(StrEnum):
    queued = "queued"
    generating = "generating"
    gating = "gating"
    publishing = "publishing"
    delivered = "delivered"
    partial = "partial"
    failed = "failed"
    refused = "refused"
    cancelled = "cancelled"
    # Drill turns settle as a draft terminal state: they never reach a channel.
    draft = "draft"


ALLOWED_TRANSITIONS: dict[TurnState, frozenset[TurnState]] = {
    TurnState.queued: frozenset({TurnState.generating, TurnState.cancelled, TurnState.failed}),
    TurnState.generating: frozenset(
        {TurnState.gating, TurnState.refused, TurnState.cancelled, TurnState.failed}
    ),
    TurnState.gating: frozenset(
        {
            TurnState.publishing,
            TurnState.refused,
            TurnState.cancelled,
            TurnState.draft,
            TurnState.failed,
        }
    ),
    TurnState.publishing: frozenset(
        {
            TurnState.delivered,
            TurnState.partial,
            TurnState.failed,
            TurnState.draft,
            TurnState.cancelled,
        }
    ),
    TurnState.delivered: frozenset(),
    TurnState.partial: frozenset({TurnState.delivered}),
    TurnState.failed: frozenset({TurnState.partial, TurnState.delivered}),
    TurnState.refused: frozenset(),
    TurnState.cancelled: frozenset(),
    TurnState.draft: frozenset(),
}


def assert_transition(a: TurnState | str, b: TurnState | str) -> None:
    """Raise ValueError unless ``a -> b`` is an allowed turn-state edge."""
    src, dst = TurnState(a), TurnState(b)
    if dst not in ALLOWED_TRANSITIONS.get(src, frozenset()):
        raise ValueError(f"illegal turn transition: {src.value} -> {dst.value}")


class GateDecision(BaseModel):
    """Governance outcome; strictly separated from delivery results."""

    model_config = ConfigDict(frozen=True)

    decision: str = "pass"
    final_text: str = ""
    category: str = "normal"
    recurrence: str = "one_off"
    reason: str = ""
    memo: str = ""
    usage: dict[str, int] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _enforce_recurrence(self) -> GateDecision:
        if self.decision not in {"pass", "replace", "refuse"}:
            raise ValueError("decision must be pass, replace or refuse")
        if self.category not in {
            "normal",
            "identity",
            "injection",
            "off_topic",
            "not_speakable",
        }:
            raise ValueError("unknown gate category")
        if self.recurrence not in {"one_off", "systemic"}:
            raise ValueError("recurrence must be one_off or systemic")
        # RFC-0001 §5.2: systemic MUST carry memo text.
        if self.recurrence == "systemic" and not self.memo.strip():
            raise ValueError("systemic decision must carry a memo")
        return self

    @property
    def publishable(self) -> bool:
        return self.decision in {"pass", "replace"} and bool(self.final_text.strip())


class DeliveryStatus(StrEnum):
    sent = "sent"
    partial = "partial"
    failed = "failed"
    draft = "draft"


class OutboxStatus(StrEnum):
    pending = "pending"
    attempting = "attempting"
    sent = "sent"
    failed = "failed"
    # Terminal: permanent failure or attempts exhausted; never retried again.
    dead = "dead"


class LLMResult(BaseModel):
    text: str
    model: str = ""
    usage: dict[str, int] = Field(default_factory=dict)


class TurnEvent(BaseModel):
    id: int | None = None
    turn_id: str
    seq: int
    ts: str
    type: str
    payload: dict[str, Any] = Field(default_factory=dict)


class OutboxItem(BaseModel):
    id: str
    turn_id: str
    session_id: str
    segment_index: int
    segment_count: int
    text: str
    status: str = OutboxStatus.pending.value
    attempts: int = 0
    next_at: str | None = None
    last_error: str | None = None


class TurnView(BaseModel):
    id: str
    session_id: str
    bot_id: str = "bot"
    source: str = "web"
    mode: str = "chat"
    state: str = TurnState.queued.value
    gate_json: dict[str, Any] | None = None
    delivery_json: dict[str, Any] | None = None
    candidate: str = ""
    reply_text: str = ""
    input_text: str = ""
    trace_id: str = ""
    created_at: str = ""
    updated_at: str = ""
