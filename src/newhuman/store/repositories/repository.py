from __future__ import annotations

import json
from uuid import uuid4

from newhuman.domain.events import PublishedMessage
from newhuman.domain.persona import Persona
from newhuman.store.db import (
    AuthLogRow,
    CorrectionRow,
    PersonaVersionRow,
    PostDecisionRow,
    PublishedMessageRow,
    RawMessageRow,
)


class Repository:
    def __init__(self, session):
        self.session = session

    def save_raw_message(self, event) -> None:
        self.session.add(
            RawMessageRow(
                id=uuid4().hex,
                group_id=event.group_id,
                sender_id=event.sender_id,
                text=event.text,
                timestamp=event.timestamp,
                metadata_json=json.dumps(event.metadata, ensure_ascii=False),
            )
        )
        self.session.commit()

    def get_persona(self, group_id: str) -> Persona | None:
        rows = (
            self.session.query(PersonaVersionRow)
            .filter(PersonaVersionRow.group_id == group_id)
            .order_by(PersonaVersionRow.version.desc())
            .all()
        )
        if not rows:
            return None
        return Persona.model_validate_json(rows[0].persona_json)

    def save_persona(self, group_id: str, persona: Persona, operator: str, command: str) -> None:
        self.session.add(
            PersonaVersionRow(
                id=uuid4().hex,
                group_id=group_id,
                version=persona.version,
                persona_json=persona.model_dump_json(),
                created_at=persona.version,
            )
        )
        self.session.add(
            AuthLogRow(
                id=uuid4().hex,
                group_id=group_id,
                version=persona.version,
                operator=operator,
                command=command,
                created_at=persona.version,
            )
        )
        self.session.commit()

    def add_correction(self, group_id: str, text: str) -> None:
        self.session.add(
            CorrectionRow(
                id=uuid4().hex,
                group_id=group_id,
                text=text,
                timestamp=0,
                active=1,
            )
        )
        self.session.commit()

    def active_corrections(self, group_id: str) -> list[str]:
        rows = (
            self.session.query(CorrectionRow)
            .filter(CorrectionRow.group_id == group_id, CorrectionRow.active == 1)
            .all()
        )
        return [r.text for r in rows]

    def recent_published(self, group_id: str, limit: int = 10) -> list[str]:
        rows = (
            self.session.query(PublishedMessageRow)
            .filter(PublishedMessageRow.group_id == group_id)
            .order_by(PublishedMessageRow.timestamp.desc())
            .limit(limit)
            .all()
        )
        return [r.text for r in rows]

    def append_published(self, msg: PublishedMessage) -> None:
        self.session.add(
            PublishedMessageRow(
                id=msg.id,
                group_id=msg.group_id,
                text=msg.text,
                candidate_id=msg.candidate_id,
                timestamp=msg.timestamp,
            )
        )
        self.session.commit()

    def save_decision(self, result) -> None:
        self.session.add(
            PostDecisionRow(
                id=uuid4().hex,
                group_id=result.group_id,
                candidate_id=result.candidate_id,
                decision=result.decision.value,
                final_text=result.final_text,
                reason=result.reason,
                created_at=result.created_at,
            )
        )
        self.session.commit()
