"""P3 worker loop — atomically claims queued turns and executes them.

Started from the FastAPI lifespan (optional) or from ``app.worker_main``.
The loop never exits on a single turn failure: claim -> execute -> settle,
then drain the next queued turn.  Stale non-terminal turns are recovered with
an explicit policy and event; outbox rows are retried idempotently (P5).
"""

from __future__ import annotations

import asyncio
import inspect
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.adapters.db.models import TurnModel
from app.adapters.db.repositories import SQLMessageRepository
from app.adapters.db.turn_repositories import (
    SQLDialogueRepository,
    SQLLeaseRepository,
    SQLMemoRepository,
    SQLMessageRecentRepository,
    SQLOutboxRepository,
    SQLTurnRepository,
)
from app.core.config import Settings
from app.core.logging import get_logger
from app.domain.async_turns import is_terminal
from app.domain.turn import DeliveryStatus, TurnState
from app.services.dispatcher import OutboxDispatcher
from app.services.turns import TurnService

log = get_logger("worker")


class LLMFactory(Protocol):
    def __call__(self) -> Any: ...


class ChannelFactory(Protocol):
    def __call__(self, session_id: str, turn_id: str, session: Any) -> Any: ...


async def _resolve_llm(value: Any) -> Any:
    """Accept both sync factories (tests) and async factories (production)."""
    if inspect.isawaitable(value):
        return await value
    return value


class WorkerLoop:
    def __init__(
        self,
        settings: Settings,
        sessionmaker: async_sessionmaker[Any],
        llm_factory: LLMFactory,
        channel_factory: ChannelFactory,
        *,
        stale_after_seconds: float | None = None,
        recover_interval_seconds: float | None = None,
    ) -> None:
        self.settings = settings
        self.sessionmaker = sessionmaker
        self.llm_factory = llm_factory
        self.channel_factory = channel_factory
        self.interval = settings.worker_interval
        self.stale_after = (
            settings.worker_stale_after if stale_after_seconds is None else stale_after_seconds
        )
        self.recover_interval = (
            settings.worker_recover_interval
            if recover_interval_seconds is None
            else recover_interval_seconds
        )
        self.dispatcher = OutboxDispatcher(sessionmaker, channel_factory)
        self._task: asyncio.Task[None] | None = None
        self.processed = 0
        self.failed = 0

    async def start(self) -> None:
        if not self.settings.worker_enabled:
            return
        if self._task is None:
            self._task = asyncio.create_task(self._run(), name="newhuman-worker")

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task is None:
            return
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    # -- claim / recovery ---------------------------------------------------
    async def _claim(self) -> Any:
        """Claim one queued turn in its own transaction (exactly one worker wins)."""
        async with self.sessionmaker() as session:
            try:
                claimed = await SQLTurnRepository(session).claim_next_queued()
                await session.commit()
                return claimed
            except Exception:
                await session.rollback()
                raise

    async def recover_stale(self, *, requeue: bool = False) -> int:
        """Settle stale non-terminal turns; never touch completed turns.

        Default policy (``requeue=False``) marks a stale turn failed and writes
        an explanatory event: replaying a turn whose channel side effects may
        already have happened risks duplicate delivery (P5/P10).  With
        ``requeue=True`` the turn goes back to ``queued`` with a
        ``worker.requeued_stale`` event, and the dispatcher's sent-row guard
        prevents duplicate sends.

        Returns the number of recovered turns.
        """
        cutoff = datetime.now(UTC) - timedelta(seconds=self.stale_after)
        now = datetime.now(UTC)
        target = TurnState.queued.value if requeue else TurnState.failed.value
        event_type = "worker.requeued_stale" if requeue else "worker.recovered_stale"
        recovered = 0
        async with self.sessionmaker() as session:
            stale = (
                await session.scalars(
                    select(TurnModel).where(
                        TurnModel.state.in_(
                            [
                                TurnState.generating.value,
                                TurnState.gating.value,
                                TurnState.publishing.value,
                            ]
                        ),
                        TurnModel.updated_at < cutoff,
                    )
                )
            ).all()
            repo = SQLTurnRepository(session)
            for turn in stale:
                if is_terminal(turn.state):
                    continue
                # Guarded claim: only the worker whose conditional UPDATE
                # matches the observed state may write events for this turn.
                guard = await session.execute(
                    update(TurnModel)
                    .where(
                        TurnModel.id == turn.id,
                        TurnModel.state == turn.state,
                        TurnModel.updated_at < cutoff,
                    )
                    .values(state=target, updated_at=now)
                )
                if not getattr(guard, "rowcount", 0):
                    continue
                seq = await repo.next_seq(turn.id)
                await repo.append_event(
                    turn.id,
                    seq,
                    "turn.state_changed",
                    {
                        "from": turn.state,
                        "to": target,
                        "reason": f"stale after {self.stale_after:.0f}s",
                    },
                )
                await repo.append_event(
                    turn.id,
                    await repo.next_seq(turn.id),
                    event_type,
                    {"state": target, "stale_after": self.stale_after, "at": now.isoformat()},
                )
                if requeue:
                    await repo.update(turn.id, {"state": target, "input_text": turn.input_text})
                else:
                    await repo.update(
                        turn.id,
                        {
                            "state": target,
                            "delivery_json": {
                                "status": DeliveryStatus.failed.value,
                                "sent": 0,
                                "total": 0,
                                "error": "stale turn recovered by worker",
                            },
                        },
                    )
                    await repo.append_event(
                        turn.id, await repo.next_seq(turn.id), "turn.completed", {"state": target}
                    )
                recovered += 1
            await session.commit()
        if recovered:
            log.info("stale_turns_recovered", count=recovered, policy=target)
        return recovered

    # -- execution ----------------------------------------------------------
    async def _execute_claimed(self, turn: Any) -> None:
        """Execute an already-claimed turn; never create a duplicate turn."""
        async with self.sessionmaker() as session:
            repo = SQLTurnRepository(session)
            service = TurnService(
                leases=SQLLeaseRepository(session),
                turns=repo,
                events=repo,
                outbox=SQLOutboxRepository(session),
                memos=SQLMemoRepository(session),
                dialogue=SQLDialogueRepository(session),
                recent=SQLMessageRecentRepository(session),
                messages=SQLMessageRepository(session),
                uow=session,
            )
            text = turn.input_text or await self._text_from_event(repo, turn.id)
            from app.adapters.db.models import SessionModel

            session_row = await session.get(SessionModel, turn.session_id)
            session_kind = getattr(session_row, "kind", None) or "group"
            try:
                await service.run(
                    turn.session_id,
                    text,
                    source=turn.source,
                    mode=turn.mode,
                    bot_id=turn.bot_id,
                    llm=await _resolve_llm(self.llm_factory()),
                    channel=self.channel_factory(turn.session_id, turn.id, session),
                    turn_id=turn.id,
                    session_kind=session_kind,
                )
                await session.commit()
                self.processed += 1
            except Exception as exc:  # noqa: BLE001 - worker must keep running
                await session.rollback()
                await self._fail_turn(turn.id, f"turn_failed: {type(exc).__name__}")
                self.failed += 1
                log.error("turn_failed", turn_id=turn.id, error=str(exc))

    async def _text_from_event(self, repo: SQLTurnRepository, turn_id: str) -> str:
        events = await repo.list_events(turn_id)
        for event in events:
            if event.type == "turn.queued":
                return str(event.payload.get("text", ""))
        return ""

    async def _fail_turn(self, turn_id: str, error: str) -> None:
        """Force a failed state + failure event for an unrecoverable turn."""
        async with self.sessionmaker() as session:
            repo = SQLTurnRepository(session)
            current = await repo.get(turn_id)
            if current is None or is_terminal(current.state):
                return
            seq = await repo.next_seq(turn_id)
            await repo.append_event(
                turn_id,
                seq,
                "turn.state_changed",
                {"from": current.state, "to": TurnState.failed.value, "reason": "worker error"},
            )
            await repo.update(
                turn_id,
                {
                    "state": TurnState.failed.value,
                    "delivery_json": {"status": "failed", "error": error},
                },
            )
            seq = await repo.next_seq(turn_id)
            await repo.append_event(turn_id, seq, "turn.completed", {"state": "failed"})
            await session.commit()

    # -- loop ---------------------------------------------------------------
    async def _run(self) -> None:
        last_recover = 0.0
        loop = asyncio.get_running_loop()
        while True:
            try:
                now = loop.time()
                if now - last_recover >= self.recover_interval:
                    await self.recover_stale()
                    await self.dispatcher.run_once()
                    last_recover = now
                while True:
                    turn = await self._claim()
                    if turn is None:
                        break
                    await self._execute_claimed(turn)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - never let the loop die
                log.error("worker_tick_failed", error=str(exc))
            await asyncio.sleep(self.interval)

    async def run_once(self) -> int:
        """Drain queued turns plus one recovery + outbox pass (tests/one-shot)."""
        await self.recover_stale()
        await self.dispatcher.run_once()
        processed = 0
        while True:
            turn = await self._claim()
            if turn is None:
                return processed
            await self._execute_claimed(turn)
            processed += 1
