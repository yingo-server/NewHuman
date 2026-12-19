"""P5 outbox dispatcher — idempotent delivery and settlement.

TurnService enqueues every publication segment as a pending outbox row *before*
calling a channel and settles the turn from the actual per-segment outcome.
Rows left in ``pending``/``failed`` with a due ``next_at`` are retried here.

Invariants:
  * a row with status ``sent`` is never handed to the channel again;
  * retries never change a terminal turn's gate/decision outcome — they only
    update its delivery record and append delivery/turn events;
  * transient errors are retried with exponential backoff and a bounded
    attempt count; permanent errors settle as failed immediately.
"""

from __future__ import annotations

import inspect
import json
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.adapters.db.models import OutboxModel
from app.adapters.db.turn_repositories import SQLDialogueRepository, SQLTurnRepository
from app.core.logging import get_logger
from app.domain.turn import DeliveryStatus, OutboxStatus, TurnState, assert_transition

log = get_logger("outbox")


async def send_with_kind(channel: Any, session_id: str, text: str, kind: str = "group") -> None:
    """Call ``channel.send`` with a kind when the channel supports it (OneBot).

    Channels without a ``kind`` parameter (e.g. the simulated outbox) are
    called positionally so both adapters keep working."""
    try:
        params = inspect.signature(channel.send).parameters
    except (TypeError, ValueError):
        params = None
    if params is not None and "kind" in params:
        await channel.send(session_id, text, kind=kind)
    else:
        await channel.send(session_id, text)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


class ChannelFactory(Protocol):
    def __call__(self, session_id: str, turn_id: str, session: Any) -> Any: ...


class OutboxDispatcher:
    def __init__(
        self,
        sessionmaker: async_sessionmaker[Any],
        channel_factory: ChannelFactory,
        *,
        max_attempts: int = 5,
        backoff_seconds: float = 5.0,
        leases: Any | None = None,
    ) -> None:
        self.sessionmaker = sessionmaker
        self.channel_factory = channel_factory
        self.max_attempts = max_attempts
        self.backoff_seconds = backoff_seconds
        self.leases = leases

    @staticmethod
    def retryable(error: BaseException) -> bool:
        return bool(getattr(error, "retryable", True))

    @staticmethod
    def _backoff(attempts: int, base: float) -> datetime:
        return datetime.now(UTC) + timedelta(seconds=min(base * (2 ** max(0, attempts - 1)), 300))

    async def run_once(self, *, limit: int = 20) -> int:
        """Claim due rows atomically, then deliver each in its own unit of work."""
        async with self.sessionmaker() as session:
            now0 = datetime.now(UTC)
            # Reclaim rows abandoned by a crashed dispatcher: an `attempting`
            # row whose claim lease (next_at) has expired goes back to failed.
            await session.execute(
                update(OutboxModel)
                .where(
                    OutboxModel.status == OutboxStatus.attempting.value,
                    OutboxModel.next_at.is_not(None),
                    OutboxModel.next_at <= now0,
                )
                .values(
                    status=OutboxStatus.failed.value,
                    # Back off before retrying a reclaimed row: the send may
                    # actually have happened before the crash.
                    next_at=now0 + timedelta(seconds=60),
                    last_error="reclaimed after dispatcher crash",
                )
            )
            rows = (
                await session.scalars(
                    select(OutboxModel)
                    .where(
                        OutboxModel.status.in_(
                            [OutboxStatus.pending.value, OutboxStatus.failed.value]
                        )
                    )
                    .order_by(OutboxModel.id.asc())
                    .limit(limit * 4)
                )
            ).all()
            now = datetime.now(UTC)
            due = [r for r in rows if r.next_at is None or _aware(r.next_at) <= now][:limit]
            claimed: list[str] = []
            for row in due:
                # Compare-and-swap: only one dispatcher can move the row out of
                # pending/failed because the UPDATE is conditional on the
                # status+attempts we observed. Claim is committed before any
                # network call so a crash cannot double-send a claimed row.
                result = await session.execute(
                    update(OutboxModel)
                    .where(
                        OutboxModel.id == row.id,
                        OutboxModel.status.in_(
                            [OutboxStatus.pending.value, OutboxStatus.failed.value]
                        ),
                        OutboxModel.attempts == row.attempts,
                    )
                    .values(
                        status=OutboxStatus.attempting.value,
                        attempts=OutboxModel.attempts + 1,
                        # claim lease: if we crash before settling, this row is
                        # reclaimed once next_at passes.
                        next_at=datetime.now(UTC) + timedelta(seconds=120),
                    )
                    .returning(OutboxModel.id)
                )
                if result.scalar_one_or_none() is not None:
                    claimed.append(row.id)
            if claimed:
                await session.commit()
        for row_id in claimed:
            await self._deliver(row_id)
        return len(claimed)

    async def _deliver(self, row_id: str) -> None:
        async with self.sessionmaker() as session:
            row = await session.get(OutboxModel, row_id)
            if row is None or row.status != OutboxStatus.attempting.value:
                return
            attempts = int(row.attempts or 0)
            error: str | None = None
            retryable = True
            # I7/P10: verify the captured session lease before any channel
            # call.  A row whose owner lost the fence must never be sent.
            lease_owner = getattr(row, "lease_owner", None)
            if self.leases is not None and lease_owner:
                valid = await self.leases.verify(
                    row.session_id,
                    lease_owner,
                    getattr(row, "lease_fencing", 0),
                )
                if not valid:
                    repo = SQLTurnRepository(session)
                    await repo.append_event(
                        row.turn_id,
                        await repo.next_seq(row.turn_id),
                        "security.lease_lost",
                        {
                            "owner": lease_owner,
                            "fencing": getattr(row, "lease_fencing", 0),
                            "reason": "stale lease at dispatcher delivery",
                        },
                    )
                    row.status = OutboxStatus.dead.value
                    row.last_error = "stale lease: fencing lost before channel call"
                    row.next_at = None
                    await self._settle_turn(session, row.turn_id)
                    await session.commit()
                    return
            session_kind = await self._session_kind(session, row.session_id)
            try:
                await send_with_kind(
                    self.channel_factory(row.session_id, row.turn_id, session),
                    row.session_id,
                    row.text,
                    session_kind,
                )
            except Exception as exc:  # noqa: BLE001 - channel errors are data
                error = f"channel_error: {type(exc).__name__}"
                log.warning("channel_error", session_id=row.session_id, detail=str(exc))
                retryable = self.retryable(exc)
            repo = SQLTurnRepository(session)
            await repo.append_event(
                row.turn_id,
                await repo.next_seq(row.turn_id),
                "delivery.attempted",
                {"segment_index": row.segment_index, "ok": error is None, "error": error},
            )
            if error is None:
                row.status = OutboxStatus.sent.value
                row.last_error = None
                row.next_at = None
            elif retryable and attempts < self.max_attempts:
                row.status = OutboxStatus.failed.value
                row.last_error = error
                row.next_at = self._backoff(attempts, self.backoff_seconds)
            else:
                # Dead letter: never retried (a failed row with next_at=None
                # would otherwise be re-claimed on every tick forever).
                row.status = OutboxStatus.dead.value
                row.last_error = error
                row.next_at = None
            await self._settle_turn(session, row.turn_id)
            await session.commit()

    async def _session_kind(self, session: Any, session_id: str) -> str:
        """Resolve the transport kind (group/private) for a session id."""
        from app.adapters.db.models import SessionModel

        row = await session.get(SessionModel, session_id)
        return getattr(row, "kind", None) or "group"

    async def _settle_turn(self, session: Any, turn_id: str) -> None:
        """Recompute delivery from outbox rows without undoing the gate/state."""
        repo = SQLTurnRepository(session)
        turn = await repo.get(turn_id)
        if turn is None or turn.state in {
            TurnState.refused.value,
            TurnState.cancelled.value,
            TurnState.draft.value,
        }:
            return
        rows = (
            await session.scalars(select(OutboxModel).where(OutboxModel.turn_id == turn_id))
        ).all()
        if not rows:
            return
        sent = [r for r in rows if r.status == OutboxStatus.sent.value]
        total = len(rows)
        delivered = len(sent)
        if delivered == total:
            status, state = DeliveryStatus.sent, TurnState.delivered
        elif delivered > 0:
            status, state = DeliveryStatus.partial, TurnState.partial
        else:
            status, state = DeliveryStatus.failed, TurnState.failed

        # Terminal turn states are immutable: only update delivery/reply fields.
        delivery = {
            "status": status.value,
            "sent": delivered,
            "total": total,
            "published": delivered > 0,
        }
        patch: dict[str, Any] = {
            "delivery_json": json.dumps(delivery, ensure_ascii=False),
            "reply_text": "\n".join(r.text for r in sorted(sent, key=lambda r: r.segment_index)),
        }
        # Terminal turn states keep their gate outcome but their *delivery*
        # state follows the outbox: a partial retry that succeeds upgrades
        # partial -> delivered, and vice versa if a retry exhausts its budget.
        # State machine: terminal states are immutable.  The only permitted
        # re-transition is the documented partial -> delivered upgrade after a
        # successful outbox retry.
        upgrade = (
            turn.state == TurnState.partial.value and state.value == TurnState.delivered.value
        ) or (
            turn.state == TurnState.failed.value
            and state.value in {TurnState.partial.value, TurnState.delivered.value}
        )
        if turn.state != state.value and upgrade:
            assert_transition(turn.state, state.value)
            patch["state"] = state.value
            # I12: a successful retry upgraded partial -> delivered, so the
            # text is now genuinely delivered.  Flip the dialogue line written
            # at partial settlement to published so derive() can use it as a
            # style sample.  Uses the SQL repository already bound to this
            # session; legacy repos without the method are tolerated.
            dialogue_repo = SQLDialogueRepository(session)  # type: ignore[arg-type]
            upgraded = 0
            if hasattr(dialogue_repo, "mark_published"):
                upgraded = await dialogue_repo.mark_published(turn.session_id, turn_id)
            if not upgraded and state.value == TurnState.delivered.value and patch["reply_text"]:
                # A failed turn (0 sent) never wrote a dialogue line; the retry
                # delivered everything, so record it now as a published sample.
                await dialogue_repo.append(
                    {
                        "session_id": turn.session_id,
                        "role": "member",
                        "text": patch["reply_text"],
                        "turn_id": turn_id,
                        "published": True,
                        "drill": False,
                    }
                )
            await repo.append_event(
                turn_id,
                await repo.next_seq(turn_id),
                "memory.indexed",
                {"message_id": turn_id, "segments": delivered},
            )
        await repo.update(turn_id, patch)
        await repo.append_event(turn_id, await repo.next_seq(turn_id), "delivery.settled", delivery)
        if turn.state != state.value and upgrade:
            await repo.append_event(
                turn_id,
                await repo.next_seq(turn_id),
                "turn.state_changed",
                {"from": turn.state, "to": state.value, "reason": "outbox retry settled"},
            )
        log.info(
            "delivery_settled", turn_id=turn_id, status=status.value, sent=delivered, total=total
        )


def error_is_retryable(error: BaseException) -> bool:
    """Helper for services/tests: default unknown failures to retryable."""
    return OutboxDispatcher.retryable(error)
