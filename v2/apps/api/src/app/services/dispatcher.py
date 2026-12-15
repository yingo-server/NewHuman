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

import json
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.adapters.db.models import OutboxModel
from app.adapters.db.turn_repositories import SQLTurnRepository
from app.core.logging import get_logger
from app.domain.turn import DeliveryStatus, OutboxStatus, TurnState

log = get_logger("outbox")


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
    ) -> None:
        self.sessionmaker = sessionmaker
        self.channel_factory = channel_factory
        self.max_attempts = max_attempts
        self.backoff_seconds = backoff_seconds

    @staticmethod
    def retryable(error: BaseException) -> bool:
        return bool(getattr(error, "retryable", True))

    @staticmethod
    def _backoff(attempts: int, base: float) -> datetime:
        return datetime.now(UTC) + timedelta(seconds=min(base * (2 ** max(0, attempts - 1)), 300))

    async def run_once(self, *, limit: int = 20) -> int:
        """Retry all due rows (oldest first) and settle their turns."""
        async with self.sessionmaker() as session:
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
            rows = [row for row in rows if row.next_at is None or _aware(row.next_at) <= now][
                :limit
            ]
            handled = 0
            for row in rows:
                await self._retry_one(session, row)
                handled += 1
            if handled:
                await session.commit()
            return handled

    async def _retry_one(self, session: Any, row: OutboxModel) -> None:
        # Guard again inside the transaction: a concurrent dispatcher may have
        # sent this row between listing and retrying.
        fresh = await session.get(OutboxModel, row.id)
        if fresh is None or fresh.status == OutboxStatus.sent.value:
            return
        attempts = int(fresh.attempts or 0) + 1
        fresh.status = OutboxStatus.attempting.value
        fresh.attempts = attempts
        error: str | None = None
        retryable = True
        try:
            await self.channel_factory(fresh.session_id, fresh.turn_id, session).send(
                fresh.session_id, fresh.text
            )
        except Exception as exc:  # noqa: BLE001 - channel errors are data
            error = str(exc)
            retryable = self.retryable(exc)
        repo = SQLTurnRepository(session)
        await repo.append_event(
            fresh.turn_id,
            await repo.next_seq(fresh.turn_id),
            "delivery.attempted",
            {"segment_index": fresh.segment_index, "ok": error is None, "error": error},
        )
        if error is None:
            fresh.status = OutboxStatus.sent.value
            fresh.last_error = None
            fresh.next_at = None
        elif retryable and attempts < self.max_attempts:
            fresh.status = OutboxStatus.failed.value
            fresh.last_error = error
            fresh.next_at = self._backoff(attempts, self.backoff_seconds)
        else:
            fresh.status = OutboxStatus.failed.value
            fresh.last_error = error
            fresh.next_at = None
        await self._settle_turn(session, fresh.turn_id)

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
        if turn.state != state.value:
            patch["state"] = state.value
        await repo.update(turn_id, patch)
        await repo.append_event(turn_id, await repo.next_seq(turn_id), "delivery.settled", delivery)
        if turn.state != state.value:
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
