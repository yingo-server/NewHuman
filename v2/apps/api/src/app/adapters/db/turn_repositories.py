"""SQLAlchemy adapters for the P2 TurnCore repositories.

Lease acquisition is atomic and cross-process: on SQLite we rely on a
serialized write transaction, on PostgreSQL on INSERT ... ON CONFLICT DO
UPDATE with a fencing guard.  Both dialects converge on the same semantics:
a live lease blocks acquisition; an expired one is preempted with fencing+1.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import (
    DialogueEntryModel,
    IdempotencyModel,
    MemoModel,
    MessageModel,
    OutboxModel,
    SessionLeaseModel,
    TurnEventModel,
    TurnModel,
)
from app.core.security import new_id
from app.domain.entities import MessageView
from app.domain.persona import DialogueEntry
from app.domain.turn import OutboxItem, OutboxStatus, TurnEvent, TurnState, TurnView


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def _turn_view(row: TurnModel) -> TurnView:
    def load(raw: str | None) -> dict[str, Any] | None:
        if not raw:
            return None
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else None
        except (ValueError, TypeError):
            return None

    return TurnView(
        id=row.id,
        session_id=row.session_id,
        bot_id=row.bot_id,
        source=row.source,
        mode=row.mode,
        state=row.state,
        gate_json=load(row.gate_json),
        delivery_json=load(row.delivery_json),
        candidate=row.candidate or "",
        reply_text=row.reply_text or "",
        input_text=getattr(row, "input_text", "") or "",
        trace_id=getattr(row, "trace_id", "") or "",
        created_at=_aware(row.created_at).isoformat(),
        updated_at=_aware(row.updated_at).isoformat(),
    )


def _event_view(row: TurnEventModel) -> TurnEvent:
    try:
        payload = json.loads(row.payload_json)
        if not isinstance(payload, dict):
            payload = {}
    except (ValueError, TypeError):
        payload = {}
    return TurnEvent(
        id=row.id,
        turn_id=row.turn_id,
        seq=row.seq,
        ts=_aware(row.ts).isoformat(),
        type=row.type,
        payload=payload,
    )


def _outbox_view(row: OutboxModel) -> OutboxItem:
    return OutboxItem(
        id=row.id,
        turn_id=row.turn_id,
        session_id=row.session_id,
        segment_index=row.segment_index,
        segment_count=row.segment_count,
        text=row.text,
        status=row.status,
        attempts=row.attempts,
        next_at=_aware(row.next_at).isoformat() if row.next_at else None,
        last_error=row.last_error,
    )


def _memo_view(row: MemoModel) -> dict[str, Any]:
    return {
        "id": row.id,
        "session_id": row.session_id,
        "turn_id": row.turn_id,
        "category": row.category,
        "reason": row.reason,
        "suggestion": row.suggestion,
        "status": row.status,
        "read": bool(row.read),
        "created_at": _aware(row.created_at).isoformat(),
        "resolved_at": _aware(row.resolved_at).isoformat() if row.resolved_at else None,
    }


def _dialogue_view(row: DialogueEntryModel) -> DialogueEntry:
    return DialogueEntry(
        id=row.id,
        session_id=row.session_id,
        role=row.role,
        text=row.text,
        memo_id=row.memo_id,
        turn_id=row.turn_id or "",
        created_at=_aware(row.created_at).isoformat(),
        published=bool(row.published),
        drill=bool(row.drill),
    )


class SQLLeaseRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def acquire(self, session: str, ttl: int, owner: str | None = None) -> int | None:
        new_owner = owner or new_id()
        expires = _now() + timedelta(seconds=ttl)
        bind = self.session.get_bind()
        now = _now()
        insert_stmt: Any
        if bind.dialect.name == "postgresql":
            insert_stmt = pg_insert(SessionLeaseModel).values(
                session_id=session, owner=new_owner, fencing=1, expires_at=expires
            )
            conflict_stmt = insert_stmt.on_conflict_do_update(
                index_elements=["session_id"],
                set_={
                    "owner": new_owner,
                    "fencing": SessionLeaseModel.fencing + 1,
                    "expires_at": expires,
                },
                where=SessionLeaseModel.expires_at <= now,
            )
        else:
            insert_stmt = sqlite_insert(SessionLeaseModel).values(
                session_id=session, owner=new_owner, fencing=1, expires_at=expires
            )
            conflict_stmt = insert_stmt.on_conflict_do_update(
                index_elements=["session_id"],
                set_={
                    "owner": new_owner,
                    "fencing": SessionLeaseModel.fencing + 1,
                    "expires_at": expires,
                },
                where=SessionLeaseModel.expires_at <= now,
            )
        result = await self.session.execute(conflict_stmt.returning(SessionLeaseModel.fencing))
        token = result.scalar_one_or_none()
        if token is None:
            # The statement itself succeeded with zero rows; nothing to undo.
            # Rolling back here would discard earlier writes in the same
            # request unit-of-work (e.g. the idempotency claim).
            return None
        await self.session.flush()
        return int(token)

    async def renew(self, session: str, owner: str, fencing: int, ttl: int) -> bool:
        result = await self.session.execute(
            update(SessionLeaseModel)
            .where(
                SessionLeaseModel.session_id == session,
                SessionLeaseModel.owner == owner,
                SessionLeaseModel.fencing == fencing,
                SessionLeaseModel.expires_at > _now(),
            )
            .values(expires_at=_now() + timedelta(seconds=ttl))
        )
        await self.session.flush()
        return bool(getattr(result, "rowcount", 0))

    async def release(self, session: str, owner: str, fencing: int) -> bool:
        result = await self.session.execute(
            delete(SessionLeaseModel).where(
                SessionLeaseModel.session_id == session,
                SessionLeaseModel.owner == owner,
                SessionLeaseModel.fencing == fencing,
            )
        )
        await self.session.flush()
        return bool(getattr(result, "rowcount", 0))

    async def verify(self, session: str, owner: str, fencing: int) -> bool:
        row = await self.session.get(SessionLeaseModel, session)
        if row is None:
            return False
        return (
            row.owner == owner
            and int(row.fencing) == int(fencing)
            and _aware(row.expires_at) > _now()
        )


class SQLTurnRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, data: dict[str, Any]) -> TurnView:
        now = _now()
        row = TurnModel(
            id=data["id"],
            session_id=data["session_id"],
            bot_id=data.get("bot_id", "bot"),
            source=data.get("source", "web"),
            mode=data.get("mode", "chat"),
            state=data.get("state", "queued"),
            gate_json=data.get("gate_json"),
            delivery_json=data.get("delivery_json"),
            candidate=data.get("candidate", ""),
            reply_text=data.get("reply_text", ""),
            input_text=data.get("input_text", ""),
            trace_id=data.get("trace_id", ""),
            created_at=now,
            updated_at=now,
        )
        self.session.add(row)
        await self.session.flush()
        return _turn_view(row)

    async def update(self, turn_id: str, patch: dict[str, Any]) -> TurnView:
        row = await self.session.get(TurnModel, turn_id)
        if row is None:
            raise KeyError(turn_id)
        for key, value in patch.items():
            if key in {"gate_json", "delivery_json"} and isinstance(value, (dict, list)):
                value = json.dumps(value, ensure_ascii=False)
            setattr(row, key, value)
        row.updated_at = _now()
        await self.session.flush()
        return _turn_view(row)

    async def get(self, turn_id: str) -> TurnView | None:
        row = await self.session.get(TurnModel, turn_id)
        return _turn_view(row) if row else None

    async def next_seq(self, turn_id: str) -> int:
        value = await self.session.scalar(
            select(func.coalesce(func.max(TurnEventModel.seq), 0)).where(
                TurnEventModel.turn_id == turn_id
            )
        )
        return int(value or 0) + 1

    async def claim_next_queued(self) -> TurnView | None:
        """Atomically flip the oldest queued turn to generating.

        SQLite-compatible implementation: read the oldest ``queued`` row inside
        the caller's transaction, then run a *guarded* conditional UPDATE.  A
        competing worker's committed claim changes the row's state, so its
        UPDATE affects zero rows (rowcount == 0) and it retries with the next
        candidate.  This is the portable equivalent of
        ``UPDATE ... WHERE id=(SELECT ... FOR UPDATE) AND state='queued'
        RETURNING ...``; exactly one worker observes rowcount == 1.
        """
        # Portable read-then-write with a guarded conditional UPDATE.  On
        # PostgreSQL SELECT ... FOR UPDATE serializes the read; on SQLite the
        # caller's write transaction is serialized by the driver/SQLAlchemy.
        # The WHERE state='queued' + rowcount==1 guard guarantees that only
        # one worker can win a given row even if two readers see the snapshot.
        stmt = (
            select(TurnModel)
            .where(TurnModel.state == TurnState.queued.value)
            .order_by(TurnModel.created_at.asc(), TurnModel.id.asc())
        )
        bind = self.session.get_bind()
        if bind.dialect.name == "postgresql":
            stmt = stmt.with_for_update(skip_locked=True)
        row = await self.session.scalar(stmt)
        if row is None:
            return None
        guarded = (
            update(TurnModel)
            .where(
                TurnModel.id == row.id,
                TurnModel.state == TurnState.queued.value,
            )
            .values(state=TurnState.generating.value, updated_at=_now())
        )
        result = await self.session.execute(guarded)
        if int(getattr(result, "rowcount", 0) or 0) != 1:
            # Another worker won the race: do not process this row.
            return None
        await self.session.flush()
        await self.session.refresh(row)
        return _turn_view(row)

    async def append_event(
        self, turn_id: str, seq: int, event_type: str, payload: dict[str, Any]
    ) -> TurnEvent:
        row = TurnEventModel(
            turn_id=turn_id,
            seq=seq,
            ts=_now(),
            type=event_type,
            payload_json=json.dumps(payload, ensure_ascii=False, default=str),
        )
        self.session.add(row)
        await self.session.flush()
        return _event_view(row)

    async def list_events(self, turn_id: str, after_seq: int = 0) -> list[TurnEvent]:
        rows = (
            await self.session.scalars(
                select(TurnEventModel)
                .where(TurnEventModel.turn_id == turn_id, TurnEventModel.seq > after_seq)
                .order_by(TurnEventModel.seq.asc())
            )
        ).all()
        return [_event_view(row) for row in rows]


class SQLOutboxRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def enqueue_many(self, items: list[dict[str, Any]]) -> list[OutboxItem]:
        rows: list[OutboxModel] = []
        for item in items:
            row = OutboxModel(
                id=item.get("id") or new_id(),
                turn_id=item["turn_id"],
                session_id=item["session_id"],
                segment_index=item["segment_index"],
                segment_count=item["segment_count"],
                text=item["text"],
                status=item.get("status", OutboxStatus.pending.value),
                attempts=int(item.get("attempts", 0)),
                next_at=item.get("next_at"),
                last_error=item.get("last_error"),
                lease_owner=item.get("lease_owner"),
                lease_fencing=item.get("lease_fencing"),
            )
            self.session.add(row)
            rows.append(row)
        await self.session.flush()
        return [_outbox_view(row) for row in rows]

    async def list(self, turn_id: str) -> list[OutboxItem]:
        rows = (
            await self.session.scalars(
                select(OutboxModel)
                .where(OutboxModel.turn_id == turn_id)
                .order_by(OutboxModel.segment_index.asc())
            )
        ).all()
        return [_outbox_view(row) for row in rows]

    async def update(self, outbox_id: str, patch: dict[str, Any]) -> OutboxItem:
        row = await self.session.get(OutboxModel, outbox_id)
        if row is None:
            raise KeyError(outbox_id)
        for key, value in patch.items():
            setattr(row, key, value)
        await self.session.flush()
        return _outbox_view(row)


class SQLMemoRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, data: dict[str, Any]) -> dict[str, Any]:
        row = MemoModel(
            id=data.get("id") or new_id(),
            session_id=data["session_id"],
            turn_id=data["turn_id"],
            category=data.get("category", "normal"),
            reason=data.get("reason", ""),
            suggestion=data["suggestion"],
            status="pending",
            read=False,
            created_at=data.get("created_at") or _now(),
            resolved_at=None,
        )
        self.session.add(row)
        await self.session.flush()
        return _memo_view(row)

    async def get(self, memo_id: str) -> dict[str, Any] | None:
        row = await self.session.get(MemoModel, memo_id)
        return _memo_view(row) if row else None

    async def list(self, status: str = "all") -> list[dict[str, Any]]:
        stmt = select(MemoModel)
        if status != "all":
            stmt = stmt.where(MemoModel.status == status)
        rows = (await self.session.scalars(stmt.order_by(MemoModel.created_at.desc()))).all()
        return [_memo_view(row) for row in rows]

    async def resolve(
        self, memo_id: str, status: str, suggestion: str | None = None
    ) -> dict[str, Any] | None:
        values: dict[str, Any] = {"status": status, "resolved_at": _now()}
        if suggestion is not None:
            values["suggestion"] = suggestion
        # Single conditional UPDATE: only one concurrent resolver can win.
        result = await self.session.execute(
            update(MemoModel)
            .where(MemoModel.id == memo_id, MemoModel.status == "pending")
            .values(**values)
        )
        if not getattr(result, "rowcount", 0):
            return None
        await self.session.flush()
        row = await self.session.get(MemoModel, memo_id)
        return _memo_view(row) if row else None

    async def mark_read(self, memo_id: str) -> dict[str, Any] | None:
        row = await self.session.get(MemoModel, memo_id)
        if row is None:
            return None
        row.read = True
        await self.session.flush()
        return _memo_view(row)


class SQLDialogueRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list(self, session_id: str) -> list[DialogueEntry]:
        rows = (
            await self.session.scalars(
                select(DialogueEntryModel)
                .where(DialogueEntryModel.session_id == session_id)
                .order_by(DialogueEntryModel.created_at.asc(), DialogueEntryModel.id.asc())
            )
        ).all()
        return [_dialogue_view(row) for row in rows]

    async def append(self, entry: dict[str, Any]) -> DialogueEntry:
        row = DialogueEntryModel(
            id=entry.get("id") or new_id(),
            session_id=entry["session_id"],
            role=entry["role"],
            text=entry["text"],
            memo_id=entry.get("memo_id"),
            turn_id=entry.get("turn_id"),
            published=bool(entry.get("published", False)),
            drill=bool(entry.get("drill", False)),
            created_at=entry.get("created_at") or _now(),
        )
        self.session.add(row)
        await self.session.flush()
        return _dialogue_view(row)

    async def mark_published(self, session_id: str, turn_id: str) -> int:
        """Mark a turn's dialogue lines as genuinely published (I12).

        Returns the number of lines upgraded.  Idempotent: already-published
        lines are left untouched.
        """
        result = await self.session.execute(
            update(DialogueEntryModel)
            .where(
                DialogueEntryModel.session_id == session_id,
                DialogueEntryModel.turn_id == turn_id,
                DialogueEntryModel.published.is_(False),
            )
            .values(published=True)
        )
        await self.session.flush()
        return int(getattr(result, "rowcount", 0) or 0)


class SQLMessageRecentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def recent(self, session_id: str, limit: int) -> list[MessageView]:
        rows = (
            await self.session.scalars(
                select(MessageModel)
                .where(MessageModel.session_id == session_id)
                .order_by(MessageModel.ts.desc())
                .limit(limit)
            )
        ).all()
        return [
            MessageView(
                id=row.id,
                session_id=row.session_id,
                ts=_aware(row.ts),
                direction=row.direction,
                sender_id=row.sender_id,
                sender_name=row.sender_name,
                text=row.text,
                status=row.status,
            )
            for row in reversed(rows)
        ]


class SQLIdempotencyRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def claim(self, scope: str, key: str) -> bool:
        """Insert (scope, key) exactly once. True means this caller won the claim."""
        values = {"scope": scope, "key": key, "created_at": _now()}
        bind = self.session.get_bind()
        stmt: Any
        if bind.dialect.name == "postgresql":
            stmt = (
                pg_insert(IdempotencyModel)
                .values(**values)
                .on_conflict_do_nothing(index_elements=["scope", "key"])
            )
        else:
            stmt = (
                sqlite_insert(IdempotencyModel)
                .values(**values)
                .on_conflict_do_nothing(index_elements=["scope", "key"])
            )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return bool(getattr(result, "rowcount", 0))
