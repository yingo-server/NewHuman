"""TurnService — PRS TurnCore orchestration and transaction boundary.

Implements RFC-0001 §5 (state machine) and invariants I1–I12.  The service
owns unit-of-work, lease/fencing, governance, delivery settlement and event
logging.  IO happens only through injected ports/repositories.
"""

from __future__ import annotations

import asyncio
import json
import secrets
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from app.core.errors import AppError
from app.core.logging import get_logger
from app.core.security import new_id
from app.domain.gate import normalize_decision, rule_gate, segments
from app.domain.persona import derive
from app.domain.recall import published_own
from app.domain.turn import (
    DeliveryStatus,
    GateDecision,
    TurnState,
    TurnView,
    assert_transition,
)
from app.ports.generation import RecallPort
from app.services.dispatcher import error_is_retryable, send_with_kind

GateFn = Callable[[str, dict[str, Any]], Awaitable[GateDecision] | GateDecision]

log = get_logger("turns")


class UnitOfWork(Protocol):
    async def __aenter__(self) -> Any: ...
    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None: ...
    async def commit(self) -> None: ...
    async def rollback(self) -> None: ...


@dataclass
class TurnResult:
    turn: TurnView
    gate: dict[str, Any] | None = None
    delivery: dict[str, Any] | None = None
    segments: list[str] = field(default_factory=list)
    owner: str = ""
    fencing: int = 0


async def _default_gate(candidate: str, scene: dict[str, Any]) -> GateDecision:
    """Rule-based default gate (I3): real, deterministic governance."""
    return rule_gate(candidate, scene)


class _EmptyRecall:
    """Default recall port: no memory backend configured (I1 Scene 补全)."""

    async def recall(self, session_id: str, query: str, limit: int = 5) -> list[str]:
        return []


class TurnService:
    def __init__(
        self,
        leases: Any,
        turns: Any,
        events: Any,
        outbox: Any,
        memos: Any,
        dialogue: Any,
        recent: Any,
        uow: UnitOfWork,
        *,
        gate_fn: GateFn | None = None,
        gate_port: Any | None = None,
        recall: RecallPort | None = None,
        messages: Any | None = None,
        llm_timeout_seconds: int = 30,
    ) -> None:
        self.leases = leases
        self.turns = turns
        self.events = events
        self.outbox = outbox
        self.memos = memos
        self.dialogue = dialogue
        self.recent = recent
        self.uow = uow
        self.gate_fn = gate_fn or _default_gate
        self.gate_port = gate_port
        self.recall = recall or _EmptyRecall()
        self.messages = messages
        self.llm_timeout_seconds = llm_timeout_seconds

    async def _record_message(
        self,
        session_id: str,
        *,
        direction: str,
        text: str,
        sender_id: str,
        sender_name: str,
        status: str,
    ) -> None:
        """Append a row to the session transcript and bump its counters."""
        if self.messages is None or not text:
            return
        await self.messages.append(
            session_id,
            direction=direction,
            text=text,
            sender_id=sender_id,
            sender_name=sender_name,
            status=status,
        )

    # -- event helper --------------------------------------------------------
    async def _register_media(
        self,
        turn_id: str,
        session_id: str,
        mode: str,
        urls: list[str],
        media_service: Any,
        *,
        commit: bool = False,
    ) -> None:
        """Register attached media and append ``media.received`` in order.

        Runs inside the caller's unit of work; the caller commits once the
        turn (or enqueue) is settled so media events and turn events are
        persisted atomically.  Drill turns use ``scope=\"drill\"`` so M8 holds.
        """
        if not urls or media_service is None:
            return
        scope = "drill" if mode == "drill" else "global"
        for url in urls[:6]:
            asset = await media_service.register(
                {"session_id": session_id, "url": url}, scope=scope, commit=False
            )
            await self._event(
                turn_id,
                "media.received",
                {"media_id": asset["id"], "url": url, "kind": asset["kind"], "scope": scope},
            )
        if commit:
            await self.uow.commit()

    async def _event(self, turn_id: str | None, event_type: str, payload: dict[str, Any]) -> None:
        if turn_id is None:  # defensive: never emit an event without a turn id
            return
        # I9: every event carries the turn's end-to-end trace id.  The turn may
        # be created later in some paths (worker-supplied id), so a missing row
        # simply yields "" rather than failing the event append.
        trace_id = ""
        turn = await self.turns.get(turn_id)
        if turn is not None:
            trace_id = getattr(turn, "trace_id", "") or ""
        enriched = {**payload, "trace_id": trace_id}
        seq = await self.turns.next_seq(turn_id)
        await self.events.append_event(turn_id, seq, event_type, enriched)

    async def _transition(
        self, turn_id: str | None, src: TurnState, dst: TurnState, reason: str
    ) -> None:
        if turn_id is None:
            return
        assert_transition(src, dst)
        await self.turns.update(turn_id, {"state": dst.value})
        await self._event(
            turn_id,
            "turn.state_changed",
            {"from": src.value, "to": dst.value, "reason": reason},
        )

    # -- P3 async enqueue ---------------------------------------------------
    async def enqueue(
        self,
        session_id: str,
        text: str,
        *,
        turn_id: str | None = None,
        source: str = "web",
        mode: str = "chat",
        bot_id: str = "bot",
        idempotency_key: str | None = None,
        idempotency: Any = None,
        media_urls: list[str] | None = None,
        media_service: Any = None,
    ) -> TurnView:
        """Create a queued turn + turn.queued event without invoking the LLM.

        Runs inside its own unit-of-work and commits immediately so a separate
        worker process can observe and claim the turn (P9/P10).
        """
        tid = turn_id or new_id()
        trace_id = secrets.token_hex(8)
        async with self.uow:
            if idempotency_key and idempotency is not None:
                claimed = await idempotency.claim(f"turn:{bot_id}:{source}", idempotency_key)
                if not claimed:
                    raise AppError("duplicate", "Duplicate inbound message", 200)
            turn = await self.turns.create(
                {
                    "id": tid,
                    "session_id": session_id,
                    "bot_id": bot_id,
                    "source": source,
                    "mode": mode,
                    "state": TurnState.queued.value,
                    "input_text": text,
                    "trace_id": trace_id,
                }
            )
            await self._event(tid, "turn.queued", {"text": text, "source": source, "mode": mode})
            await self._register_media(
                tid, session_id, mode, media_urls or [], media_service, commit=False
            )
            await self.uow.commit()
            return turn

    # -- main entrypoint -----------------------------------------------------
    async def run(
        self,
        session_id: str,
        text: str,
        *,
        source: str = "web",
        mode: str = "chat",
        llm: Any,
        channel: Any,
        bot_id: str = "bot",
        gate_fn: GateFn | None = None,
        idempotency_key: str | None = None,
        idempotency: Any = None,
        turn_id: str | None = None,
        media_urls: list[str] | None = None,
        media_service: Any = None,
        session_kind: str = "group",
    ) -> TurnResult:
        async with self.uow:
            # 0) Inbound idempotency (I8) — optional claim before any side effect.
            if idempotency_key and idempotency is not None:
                claimed = await idempotency.claim(f"turn:{bot_id}:{source}", idempotency_key)
                if not claimed:
                    raise AppError("duplicate", "Duplicate inbound message", 200)

            # 1) Acquire the session lease (I7).
            owner = secrets.token_hex(8)
            fencing = await self.leases.acquire(session_id, 30, owner)
            if fencing is None:
                raise AppError("busy", "Session is busy", 409)
            # Commit the lease (and the idempotency claim) immediately so the
            # heartbeat's independent session can actually see and renew it;
            # an uncommitted lease row is invisible across sessions and the
            # renew would silently no-op (PG) or hit a write lock (SQLite).
            await self.uow.commit()
            tid = turn_id or new_id()
            trace_id = secrets.token_hex(8)  # I9: end-to-end trace id for this turn

            # RFC-0002 M8: media is registered before any terminal turn event,
            # in this same unit of work.  Drill media is scoped to the drill
            # session and never enters the global sticker/search library.
            await self._register_media(
                tid, session_id, mode, media_urls or [], media_service, commit=False
            )

            async def heartbeat() -> None:
                # RFC-0001 §5.5: renew before TTL/2 so a slow model chain
                # cannot legitimately lose the lease mid-turn.  Renewal runs on
                # its OWN session: sharing the request session would collide
                # with the turn's DB writes ("concurrent operations").
                while True:
                    await asyncio.sleep(10)
                    try:
                        session = getattr(self.leases, "session", None)
                        if session is not None and getattr(session, "bind", None) is not None:
                            from sqlalchemy.ext.asyncio import async_sessionmaker

                            maker = async_sessionmaker(session.bind, expire_on_commit=False)
                            async with maker() as hs:
                                await type(self.leases)(hs).renew(session_id, owner, fencing, 30)
                                await hs.commit()
                        else:
                            await self.leases.renew(session_id, owner, fencing, 30)
                    except Exception:  # noqa: BLE001 - heartbeat must never kill the turn
                        continue

            beat = asyncio.create_task(heartbeat())
            try:
                return await self._execute(
                    session_id,
                    text,
                    source=source,
                    mode=mode,
                    llm=llm,
                    channel=channel,
                    bot_id=bot_id,
                    gate_fn=gate_fn,
                    owner=owner,
                    fencing=fencing,
                    turn_id=tid,
                    trace_id=trace_id,
                    session_kind=session_kind,
                )
            except Exception as exc:  # noqa: BLE001 - settle before re-raising
                await self._settle_failed(tid, exc)
                raise
            finally:
                beat.cancel()
                try:
                    await beat
                except (asyncio.CancelledError, Exception):  # noqa: B014 - task cleanup
                    pass
                await self.leases.release(session_id, owner, fencing)
                await self.uow.commit()

    async def _settle_failed(self, turn_id: str, exc: BaseException) -> None:
        """Mark a turn failed when an unexpected exception aborts it.

        Without this a crash mid-turn leaves the row in generating/gating with
        no terminal event, so SSE clients wait forever and stale recovery has
        to guess.
        """
        from app.domain.async_turns import is_terminal

        try:
            turn = await self.turns.get(turn_id)
            if turn is None or is_terminal(turn.state):
                return
            await self.turns.update(
                turn_id,
                {
                    "delivery_json": json.dumps(
                        {"status": "failed", "sent": 0, "total": 0, "published": False},
                        ensure_ascii=False,
                    ),
                    "reply_text": "",
                },
            )
            await self._transition(turn_id, TurnState(turn.state), TurnState.failed, "exception")
            await self._event(turn_id, "turn.completed", {"state": TurnState.failed.value})
        except Exception:  # noqa: BLE001 - never mask the original error
            import logging

            logging.getLogger("newhuman.services.turns").exception(
                "settle_failed_error turn_id=%s", turn_id
            )

    async def _execute(
        self,
        session_id: str,
        text: str,
        *,
        source: str,
        mode: str,
        llm: Any,
        channel: Any,
        bot_id: str,
        gate_fn: GateFn | None,
        owner: str,
        fencing: int,
        turn_id: str | None,
        trace_id: str | None = None,
        session_kind: str = "group",
    ) -> TurnResult:
        # Prefer the trace id already persisted by enqueue() for this turn id
        # (worker path); otherwise use the one minted by run() (I9).
        existing_trace = ""
        prior = await self.turns.get(turn_id)
        if prior is not None:
            existing_trace = getattr(prior, "trace_id", "") or ""
        trace_id = existing_trace or trace_id or secrets.token_hex(8)

        # 2) Create turn and enqueue.  When a worker hands us a turn that was
        # already queued (and whose turn.queued event already exists), skip
        # creation entirely: never duplicate the turn or its enqueue event.
        existing = await self.turns.get(turn_id)
        if existing is not None:
            turn = existing
            queued_events = await self.turns.list_events(turn_id)
            if not any(
                (getattr(event, "type", None) or event.get("type")) == "turn.queued"
                for event in queued_events
            ):
                await self._event(
                    turn_id, "turn.queued", {"text": text, "source": source, "mode": mode}
                )
        else:
            turn = await self.turns.create(
                {
                    "id": turn_id,
                    "session_id": session_id,
                    "bot_id": bot_id,
                    "source": source,
                    "mode": mode,
                    "state": TurnState.queued.value,
                    "input_text": text,
                    "trace_id": trace_id,
                }
            )
            await self._event(
                turn_id, "turn.queued", {"text": text, "source": source, "mode": mode}
            )
        await self._transition(turn_id, TurnState.queued, TurnState.generating, "claim")

        # 3) Derive persona from the immutable dialogue snapshot; read recent msgs.
        entries = await self.dialogue.list(session_id)
        recent = await self.recent.recent(session_id, 20)
        situation = [m.text for m in recent]
        await self._record_message(
            session_id,
            direction="in",
            text=text,
            sender_id=source,
            sender_name=source,
            status="received",
        )
        persona = derive(entries, mode=mode, sender=source, situation=situation)
        # I1 Scene 补全: own = this session's genuinely published bot lines;
        # recalled = vector/memory recall (empty by default).  The very same
        # dict is handed to the LLM prompt builder and to the gate.
        own = published_own(entries, limit=10)
        recalled = list(await self.recall.recall(session_id, text, limit=5))[:5]
        await self._event(
            turn_id,
            "persona.derived",
            {
                "constraints": persona.constraints,
                "facts": persona.facts,
                "style_samples": persona.style_samples,
                "mode": persona.mode,
                "own_count": len(own),
                "recalled_count": len(recalled),
            },
        )
        scene: dict[str, Any] = {
            "persona": persona,
            "recent": situation,
            "own": own,
            "recalled": recalled,
            "latest": text,
            "session_id": session_id,
            "source": source,
            "mode": mode,
        }
        await self._event(turn_id, "scene.recalled", {"recalled": recalled})
        await self._transition(turn_id, TurnState.generating, TurnState.gating, "candidate")

        # 4) Generate candidate (I9: record request, model and real latency).
        model_ref = getattr(llm, "model", None) or "default"
        provider = getattr(llm, "provider", None) or "default"
        await self._event(
            turn_id,
            "llm.requested",
            {
                "model": model_ref,
                "provider": provider,
                "model_ref": model_ref,
                "resolved_provider": provider,
                "resolved_model": model_ref,
            },
        )
        started = time.perf_counter()
        llm_result = await llm.generate(
            self._system_prompt(persona), self._user_prompt(scene, text)
        )
        duration_ms = max(1, round((time.perf_counter() - started) * 1000))
        candidate = (llm_result.text or "").strip()
        await self.turns.update(turn_id, {"candidate": candidate})
        await self._event(
            turn_id,
            "llm.responded",
            {
                "usage": llm_result.usage,
                "model": getattr(llm_result, "model", None) or model_ref,
                "provider": provider,
                "duration_ms": duration_ms,
            },
        )

        # 4b) Empty / PASS sentinel -> refuse without delivery (I3/I4).
        if not candidate or candidate.upper() == "PASS":
            await self.turns.update(
                turn_id,
                {
                    "gate_json": json.dumps(
                        GateDecision(
                            decision="refuse",
                            category="not_speakable",
                            final_text="",
                            reason="empty candidate or PASS",
                        ).model_dump(mode="json"),
                        ensure_ascii=False,
                    ),
                    "delivery_json": json.dumps(
                        {"status": DeliveryStatus.failed.value, "sent": 0, "total": 0},
                        ensure_ascii=False,
                    ),
                },
            )
            await self._event(
                turn_id,
                "gate.decided",
                {
                    "decision": "refuse",
                    "category": "not_speakable",
                    "reason": "empty candidate",
                    "source": "rule",
                },
            )
            await self._transition(turn_id, TurnState.gating, TurnState.refused, "not_speakable")
            await self._event(turn_id, "turn.completed", {"state": TurnState.refused.value})
            return TurnResult(
                turn=await self.turns.get(turn_id) or turn,
                gate={"decision": "refuse", "category": "not_speakable"},
                delivery={"status": DeliveryStatus.failed.value},
            )

        # 5) Gate decision. Priority: per-run injected gate_fn (tests) > GatePort
        # > rule gate default.  All paths are real governance decisions (I3).
        gate_source = "rule"
        if gate_fn is not None:
            gate_call = gate_fn
            gate_source = "injected"
        elif self.gate_port is not None:
            port = self.gate_port
            gate_call = port.audit if hasattr(port, "audit") else port
            gate_source = "injected"
        elif self.gate_fn is not _default_gate:
            gate_call = self.gate_fn
            gate_source = "injected"
        else:
            gate_call = self.gate_fn
        raw = gate_call(candidate, scene)
        decision = await raw if hasattr(raw, "__await__") else raw
        decision = normalize_decision(decision)
        if decision.decision != "refuse" and not decision.final_text.strip():
            # A pass/replace without text would publish nothing; refuse it.
            # Refusals legitimately carry an empty final_text and must keep
            # their category (e.g. injection) intact (I3/I11).
            decision = normalize_decision(
                {
                    **decision.model_dump(),
                    "decision": "refuse",
                    "category": "not_speakable",
                    "reason": "gate produced empty final text",
                }
            )
        await self.turns.update(
            turn_id, {"gate_json": json.dumps(decision.model_dump(mode="json"), ensure_ascii=False)}
        )
        await self._event(
            turn_id,
            "gate.decided",
            {
                "decision": decision.decision,
                "category": decision.category,
                "recurrence": decision.recurrence,
                "reason": decision.reason,
                "source": gate_source,
            },
        )

        # 5b) Systemic -> memo pending; persona source untouched until approval (P7/I11).
        if decision.recurrence == "systemic":
            memo = await self.memos.create(
                {
                    "session_id": session_id,
                    "turn_id": turn_id,
                    "category": decision.category,
                    "reason": decision.reason,
                    "suggestion": decision.memo,
                }
            )
            await self._event(turn_id, "memo.created", {"memo_id": memo["id"], "status": "pending"})

        # Gate refusal -> no publication.
        if decision.decision == "refuse":
            await self._transition(turn_id, TurnState.gating, TurnState.refused, decision.reason)
            await self.turns.update(
                turn_id,
                {
                    "delivery_json": json.dumps(
                        {"status": DeliveryStatus.failed.value, "sent": 0, "total": 0},
                        ensure_ascii=False,
                    )
                },
            )
            await self._event(turn_id, "turn.completed", {"state": TurnState.refused.value})
            return TurnResult(
                turn=await self.turns.get(turn_id) or turn,
                gate=decision.model_dump(mode="json"),
                delivery={"status": DeliveryStatus.failed.value},
            )

        is_drill = mode == "drill"

        # 6) Drill: draft delivery, never publish, never add style samples (P6/I6/I12).
        if is_drill:
            marked = f"[演练] {decision.final_text}"
            await self.dialogue.append(
                {
                    "session_id": session_id,
                    "role": "system",
                    "text": marked,
                    "turn_id": turn_id,
                    "drill": True,
                    "published": False,
                }
            )
            parts = segments(decision.final_text)
            await self._record_message(
                session_id,
                direction="out",
                text=decision.final_text,
                sender_id=bot_id,
                sender_name=bot_id,
                status=DeliveryStatus.draft.value,
            )
            await self._transition(turn_id, TurnState.gating, TurnState.publishing, "drill")
            await self._event(turn_id, "outbox.enqueued", {"segments": parts, "draft": True})
            await self._transition(
                turn_id, TurnState.publishing, TurnState.draft, "drill no publish"
            )
            delivery = {
                "status": DeliveryStatus.draft.value,
                "sent": 0,
                "total": len(parts),
                "published": False,
            }
            await self.turns.update(
                turn_id,
                {
                    "delivery_json": json.dumps(delivery, ensure_ascii=False),
                    "reply_text": "",
                },
            )
            await self._event(turn_id, "delivery.settled", delivery)
            await self._event(turn_id, "turn.completed", {"state": TurnState.draft.value})
            return TurnResult(
                turn=await self.turns.get(turn_id) or turn,
                gate=decision.model_dump(mode="json"),
                delivery=delivery,
                segments=parts,
                owner=owner,
                fencing=fencing,
            )

        # 6b) Publish: fencing check (P10/I7) before any channel call.
        if not await self.leases.verify(session_id, owner, fencing):
            await self._event(
                turn_id,
                "security.lease_lost",
                {"owner": owner, "fencing": fencing, "reason": "fencing lost before publish"},
            )
            delivery = {"status": DeliveryStatus.failed.value, "sent": 0, "total": 0}
            await self._transition(turn_id, TurnState.gating, TurnState.publishing, "publish")
            await self._transition(turn_id, TurnState.publishing, TurnState.failed, "lease_lost")
            await self.turns.update(
                turn_id,
                {
                    "delivery_json": json.dumps(delivery, ensure_ascii=False),
                    "reply_text": "",
                },
            )
            await self._event(turn_id, "delivery.settled", delivery)
            await self._event(turn_id, "turn.completed", {"state": TurnState.failed.value})
            return TurnResult(
                turn=await self.turns.get(turn_id) or turn,
                gate=decision.model_dump(mode="json"),
                delivery=delivery,
                owner=owner,
                fencing=fencing,
            )

        parts = segments(decision.final_text)
        outbox_rows = await self.outbox.enqueue_many(
            [
                {
                    "turn_id": turn_id,
                    "session_id": session_id,
                    "segment_index": idx,
                    "segment_count": len(parts),
                    "text": segment,
                    "status": "pending",
                    "attempts": 0,
                    "lease_owner": owner,
                    "lease_fencing": fencing,
                }
                for idx, segment in enumerate(parts)
            ]
        )
        await self._transition(turn_id, TurnState.gating, TurnState.publishing, "publish")
        await self._event(turn_id, "outbox.enqueued", {"segments": parts})

        sent_texts: list[str] = []
        for idx, row in enumerate(outbox_rows):
            # P5: the row already exists as pending/attempting before the
            # channel call — delivery is a side effect, not a return value.
            # P10: re-check the fence before EVERY segment, not just once.
            if not await self.leases.verify(session_id, owner, fencing):
                await self._event(
                    turn_id,
                    "security.lease_lost",
                    {"owner": owner, "fencing": fencing, "reason": "fencing lost before segment"},
                )
                await self.outbox.update(row.id, {"status": "pending"})
                break
            await self.outbox.update(row.id, {"status": "attempting", "attempts": row.attempts + 1})
            try:
                await send_with_kind(channel, session_id, parts[idx], session_kind)
                error: str | None = None
                retryable = False
            except Exception as exc:  # noqa: BLE001 - channel errors are data
                error = f"channel_error: {type(exc).__name__}"
                log.warning("channel_error", session_id=session_id, detail=str(exc))
                retryable = error_is_retryable(exc)
            await self._event(
                turn_id,
                "delivery.attempted",
                {"segment_index": idx, "ok": error is None, "error": error},
            )
            if error is None:
                await self.outbox.update(row.id, {"status": "sent", "last_error": None})
                sent_texts.append(parts[idx])
            else:
                await self.outbox.update(
                    row.id,
                    {
                        "status": "failed",
                        "last_error": error,
                        "next_at": (
                            datetime.now(UTC) + timedelta(seconds=5) if retryable else None
                        ),
                    },
                )
                # Stop on the first failed segment: later segments remain
                # pending for the dispatcher and are retried idempotently.
                break

        total = len(parts)
        delivered = len(sent_texts)
        if delivered == total:
            status = DeliveryStatus.sent
            terminal = TurnState.delivered
        elif delivered > 0:
            status = DeliveryStatus.partial
            terminal = TurnState.partial
        else:
            status = DeliveryStatus.failed
            terminal = TurnState.failed

        # I5 / I12: only actually-delivered text is indexed; only sent turns
        # contribute style samples (handled by persona.derive via published flag).
        reply_text = "\n".join(sent_texts)
        if sent_texts:
            await self._record_message(
                session_id,
                direction="out",
                text=reply_text,
                sender_id=bot_id,
                sender_name=bot_id,
                status=status.value,
            )
            await self.dialogue.append(
                {
                    "session_id": session_id,
                    "role": "member",
                    "text": reply_text,
                    "turn_id": turn_id,
                    "published": status == DeliveryStatus.sent,
                    "drill": False,
                }
            )
            await self._event(
                turn_id, "memory.indexed", {"message_id": turn_id, "segments": len(sent_texts)}
            )
        else:
            # No deliverable text: still record the memory indexing decision
            # (I9) so every turn has a traceable memory outcome.
            await self._event(turn_id, "memory.indexed", {"message_id": turn_id, "segments": 0})
        await self._transition(turn_id, TurnState.publishing, terminal, status.value)
        delivery = {
            "status": status.value,
            "sent": delivered,
            "total": total,
            "published": delivered > 0,
        }
        await self.turns.update(
            turn_id,
            {
                "delivery_json": json.dumps(delivery, ensure_ascii=False),
                "reply_text": reply_text,
            },
        )
        await self._event(turn_id, "delivery.settled", delivery)
        await self._event(turn_id, "turn.completed", {"state": terminal.value})
        return TurnResult(
            turn=await self.turns.get(turn_id) or turn,
            gate=decision.model_dump(mode="json"),
            delivery=delivery,
            segments=parts,
            owner=owner,
            fencing=fencing,
        )

    @staticmethod
    def _system_prompt(persona: Any) -> str:
        lines = ["[PersonaState — derived]", "Mode: " + persona.mode]
        if persona.constraints:
            lines.append("Constraints: " + " | ".join(persona.constraints))
        if persona.facts:
            lines.append("Facts: " + " | ".join(persona.facts))
        if persona.style_samples:
            lines.append("Style samples: " + " | ".join(persona.style_samples))
        return "\n".join(lines)

    @staticmethod
    def _user_prompt(scene: dict[str, Any], text: str) -> str:
        lines = ["Latest message: " + text]
        if scene["recent"]:
            lines.append("Recent: " + " | ".join(scene["recent"][-5:]))
        if scene.get("own"):
            lines.append("Own: " + " | ".join(scene["own"][-5:]))
        if scene.get("recalled"):
            lines.append("Recalled: " + " | ".join(scene["recalled"][:5]))
        return "\n".join(lines)
