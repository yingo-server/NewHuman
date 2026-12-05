from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


def now_ts() -> int:
    return int(datetime.now(tz=timezone.utc).timestamp())


class EventKind(str, Enum):
    GROUP_MESSAGE = "group_message"
    EDIT_COMMAND = "edit_command"
    CHAT_MODE = "chat_mode"


class GroupEvent(BaseModel):
    kind: EventKind
    group_id: str
    sender_id: str
    text: str
    timestamp: int = Field(default_factory=now_ts)
    mentioned_bot: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)


class Decision(str, Enum):
    PASS = "PASS"
    REFUSE = "REFUSE"


class Candidate(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    group_id: str
    text: str
    raw_draft: str = ""
    source_event: GroupEvent | None = None
    created_at: int = Field(default_factory=now_ts)


class PostResult(BaseModel):
    decision: Decision
    final_text: str | None = None
    reason: str | None = None
    category: str = "normal"
    test_feedback: str | None = None
    repair_type: str | None = None
    candidate_id: str | None = None
    group_id: str = ""
    created_at: int = Field(default_factory=now_ts)

    @classmethod
    def refuse_reason(cls, reason: str, group_id: str = "", category: str = "quality") -> "PostResult":
        return cls(decision=Decision.REFUSE, reason=reason, category=category, group_id=group_id)


class PublishedMessage(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    group_id: str
    text: str
    candidate_id: str | None = None
    timestamp: int = Field(default_factory=now_ts)


class Correction(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    group_id: str
    text: str
    timestamp: int = Field(default_factory=now_ts)
    active: bool = True
