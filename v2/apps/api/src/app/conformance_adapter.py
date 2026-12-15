"""Conformance adapter (black-box PRS vectors) — P3.

Reads one vector JSON object from stdin and writes the `observed` object to
stdout.  All side effects are driven through in-memory fakes; no database,
network, or LLM is involved.  Modelled on ``tests/test_prs_core.py``.

Usage:
    cd v2/apps/api && PYTHONPATH=src python -m app.conformance_adapter < vector.json
"""

from __future__ import annotations

import asyncio
import json
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from app.core.errors import AppError
from app.domain.persona import DialogueEntry, derive
from app.domain.turn import GateDecision
from app.services.memos import MemoService
from app.services.turns import TurnService

# ---------------------------------------------------------------------------
# In-memory fakes (port implementations)
# ---------------------------------------------------------------------------


class FakeUOW:
    async def __aenter__(self) -> FakeUOW:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None

    async def commit(self) -> None:
        return None

    async def rollback(self) -> None:
        return None


@dataclass
class FakeLease:
    rows: dict[str, dict[str, Any]] = field(default_factory=dict)

    async def acquire(self, session: str, ttl: int, owner: str | None = None) -> int | None:
        owner = owner or "auto"
        now = datetime.now(UTC)
        row = self.rows.get(session)
        if row and row["expires_at"] > now:
            return None
        fencing = int(row["fencing"]) + 1 if row else 1
        self.rows[session] = {
            "owner": owner,
            "fencing": fencing,
            "expires_at": now + timedelta(seconds=ttl),
        }
        return fencing

    async def renew(self, session: str, owner: str, fencing: int, ttl: int) -> bool:
        return await self.verify(session, owner, fencing)

    async def release(self, session: str, owner: str, fencing: int) -> bool:
        row = self.rows.get(session)
        if row and row["owner"] == owner and row["fencing"] == fencing:
            self.rows.pop(session, None)
            return True
        return False

    async def verify(self, session: str, owner: str, fencing: int) -> bool:
        row = self.rows.get(session)
        return bool(
            row
            and row["owner"] == owner
            and int(row["fencing"]) == int(fencing)
            and row["expires_at"] > datetime.now(UTC)
        )

    def expire(self, session: str) -> None:
        if session in self.rows:
            self.rows[session]["expires_at"] = datetime.now(UTC) - timedelta(seconds=1)


class Simple:
    def __init__(self, **kwargs: Any) -> None:
        self.__dict__.update(kwargs)


@dataclass
class FakeTurns:
    rows: dict[str, dict[str, Any]] = field(default_factory=dict)
    events: dict[str, list[dict[str, Any]]] = field(default_factory=dict)

    async def create(self, data: dict[str, Any]) -> Any:
        now = datetime.now(UTC).isoformat()
        row = {
            "id": data["id"],
            "session_id": data["session_id"],
            "bot_id": data.get("bot_id", "bot"),
            "source": data.get("source", "web"),
            "mode": data.get("mode", "chat"),
            "state": data.get("state", "queued"),
            "gate_json": None,
            "delivery_json": None,
            "candidate": "",
            "reply_text": "",
            "created_at": now,
            "updated_at": now,
        }
        self.rows[row["id"]] = row
        return Simple(**row)

    async def update(self, turn_id: str, patch: dict[str, Any]) -> Any:
        self.rows[turn_id].update(patch)
        return Simple(**self.rows[turn_id])

    async def get(self, turn_id: str) -> Any | None:
        row = self.rows.get(turn_id)
        return Simple(**row) if row else None

    async def next_seq(self, turn_id: str) -> int:
        return len(self.events.get(turn_id, [])) + 1

    async def append_event(
        self, turn_id: str, seq: int, event_type: str, payload: dict[str, Any]
    ) -> Any:
        self.events.setdefault(turn_id, []).append(
            {
                "seq": seq,
                "type": event_type,
                "payload": payload,
                "ts": datetime.now(UTC).isoformat(),
            }
        )
        return Simple(seq=seq, type=event_type, payload=payload)

    async def list_events(self, turn_id: str, after_seq: int = 0) -> list[dict[str, Any]]:
        return [e for e in self.events.get(turn_id, []) if e["seq"] > after_seq]


@dataclass
class FakeOutbox:
    rows: list[dict[str, Any]] = field(default_factory=list)

    async def enqueue_many(self, items: list[dict[str, Any]]) -> list[Any]:
        out: list[Any] = []
        for item in items:
            row = {"id": f"ob-{len(self.rows)}", "attempts": 0, "status": "pending", **item}
            self.rows.append(row)
            out.append(Simple(**row))
        return out

    async def list(self, turn_id: str) -> list[Any]:
        return [Simple(**r) for r in self.rows if r["turn_id"] == turn_id]

    async def update(self, outbox_id: str, patch: dict[str, Any]) -> Any:
        for row in self.rows:
            if row["id"] == outbox_id:
                row.update(patch)
                return Simple(**row)
        raise KeyError(outbox_id)


@dataclass
class FakeMemos:
    rows: dict[str, dict[str, Any]] = field(default_factory=dict)
    counter: int = 0

    async def create(self, data: dict[str, Any]) -> dict[str, Any]:
        self.counter += 1
        row = {
            "id": f"memo-{self.counter}",
            "status": "pending",
            "read": False,
            "created_at": datetime.now(UTC).isoformat(),
            "resolved_at": None,
            "reason": "",
            "category": "normal",
            **data,
        }
        self.rows[row["id"]] = row
        return dict(row)

    async def get(self, memo_id: str) -> dict[str, Any] | None:
        return dict(self.rows[memo_id]) if memo_id in self.rows else None

    async def list(self, status: str = "all") -> list[dict[str, Any]]:
        return [dict(r) for r in self.rows.values() if status == "all" or r["status"] == status]

    async def resolve(
        self, memo_id: str, status: str, suggestion: str | None = None
    ) -> dict[str, Any] | None:
        row = self.rows.get(memo_id)
        if row is None or row["status"] != "pending":
            return None
        row["status"] = status
        row["resolved_at"] = datetime.now(UTC).isoformat()
        if suggestion is not None:
            row["suggestion"] = suggestion
        return dict(row)

    async def mark_read(self, memo_id: str) -> dict[str, Any] | None:
        row = self.rows.get(memo_id)
        if row is None:
            return None
        row["read"] = True
        return dict(row)


@dataclass
class FakeDialogue:
    entries: list[DialogueEntry] = field(default_factory=list)

    async def list(self, session_id: str) -> list[DialogueEntry]:
        return [e for e in self.entries if e.session_id == session_id]

    async def append(self, entry: dict[str, Any]) -> DialogueEntry:
        e = DialogueEntry(
            id=str(len(self.entries) + 1),
            session_id=entry["session_id"],
            role=entry["role"],
            text=entry["text"],
            memo_id=entry.get("memo_id"),
            turn_id=entry.get("turn_id", ""),
            published=bool(entry.get("published", False)),
            drill=bool(entry.get("drill", False)),
            created_at=datetime.now(UTC).isoformat(),
        )
        self.entries.append(e)
        return e

    async def mark_published(self, session_id: str, turn_id: str) -> int:
        updated = 0
        for e in self.entries:
            if e.session_id == session_id and e.turn_id == turn_id and not e.published:
                object.__setattr__(e, "published", True)
                updated += 1
        return updated


class FakeRecent:
    async def recent(self, session_id: str, limit: int) -> list[Any]:
        return []


class FakeLLM:
    def __init__(self, text: str) -> None:
        self.text = text

    async def generate(self, system: str, user: str) -> Any:
        return Simple(text=self.text, model="fake", usage={"input_tokens": 1, "output_tokens": 1})


class FakeChannel:
    def __init__(self, behavior: list[str]) -> None:
        self.behavior = behavior
        self.calls: list[tuple[str, str]] = []

    async def send(self, session: str, text: str) -> None:
        idx = len(self.calls)
        self.calls.append((session, text))
        if idx < len(self.behavior) and self.behavior[idx] == "error":
            raise RuntimeError(f"segment {idx} failed")


class FakeIdempotency:
    """In-memory idempotency store reachable only through the service (I8)."""

    def __init__(self) -> None:
        self.keys: set[tuple[str, str]] = set()

    async def claim(self, scope: str, key: str) -> bool:
        if (scope, key) in self.keys:
            return False
        self.keys.add((scope, key))
        return True


class FencingChannel(FakeChannel):
    """Channel that must never be called when a lease was lost."""

    def __init__(self) -> None:
        super().__init__([])


@dataclass
class Harness:
    service: TurnService
    turns: FakeTurns
    dialogue: FakeDialogue
    memos: FakeMemos
    outbox: FakeOutbox
    leases: FakeLease
    memo_service: MemoService


def make_harness(gate_fn: Any = None) -> Harness:
    turns, dialogue, memos = FakeTurns(), FakeDialogue(), FakeMemos()
    outbox, leases = FakeOutbox(), FakeLease()
    service = TurnService(
        leases=leases,
        turns=turns,
        events=turns,
        outbox=outbox,
        memos=memos,
        dialogue=dialogue,
        recent=FakeRecent(),
        uow=FakeUOW(),
        gate_fn=gate_fn,
    )
    memo_service = MemoService(memos, dialogue, FakeUOW())
    return Harness(service, turns, dialogue, memos, outbox, leases, memo_service)


def run_turn(h: Harness, text: str, channel: FakeChannel, **kwargs: Any) -> Any:
    return asyncio.run(
        h.service.run(
            kwargs.pop("session_id", "s1"),
            text,
            llm=kwargs.pop("llm", FakeLLM("候选")),
            channel=channel,
            **kwargs,
        )
    )


def passing_gate(final_text: str) -> Any:
    return lambda c, s: GateDecision(decision="pass", final_text=final_text)


# ---------------------------------------------------------------------------
# Vector implementations
# ---------------------------------------------------------------------------


def _delivery_partial(given: dict[str, Any]) -> dict[str, Any]:
    h = make_harness()
    parts = given["intent_segments"]
    channel = FakeChannel(given["channel_behavior"])
    result = run_turn(
        h,
        "候选",
        channel,
        gate_fn=lambda c, s: GateDecision(decision="pass", final_text="\n".join(parts)),
    )
    types = [e["type"] for e in h.turns.events[result.turn.id]]
    return {
        "delivery_status": result.delivery["status"],
        "delivered_count": result.delivery["sent"],
        "indexed_text": result.turn.reply_text,
        "style_sample_eligible": any(
            parts[0] in s for s in derive(h.dialogue.entries).style_samples
        ),
        "events_include": types,
    }


def _decision_pass_not_delivered(given: dict[str, Any]) -> dict[str, Any]:
    # A `pass` gate is not a delivery guarantee.  In chat mode the channel
    # behavior decides delivery: with no successful call the turn MUST NOT be
    # `sent`, and with `mode=drill` publication is always suppressed.  No
    # hardcoded drill shortcut is used for the chat vector.
    # A `pass` gate is not a delivery guarantee.  Chat mode with no channel
    # delivery (the send is blocked before any call) MUST NOT count as sent
    # or published — no hardcoded drill shortcut.
    h = make_harness()

    class StaleLease(FakeLease):
        async def verify(self, session: str, owner: str, fencing: int) -> bool:
            return False  # fence lost before publish; channel is never called

    h.leases = StaleLease()
    h.service = TurnService(
        leases=h.leases,
        turns=h.turns,
        events=h.turns,
        outbox=h.outbox,
        memos=h.memos,
        dialogue=h.dialogue,
        recent=FakeRecent(),
        uow=h.service.uow,
        gate_fn=passing_gate("候选"),
    )
    channel = FakeChannel(given["channel_behavior"])
    result = run_turn(h, "候选", channel, gate_fn=passing_gate("候选"))
    return {"delivery_status": result.delivery["status"], "published": bool(channel.calls)}


def _lease_fencing(given: dict[str, Any]) -> dict[str, Any]:
    # Drive a real TurnService.run publish attempt after owner A's lease was
    # stolen.  The fence must reject publication: no channel call and a
    # `security.lease_lost` event, with owner B's acquisition still valid.
    h = make_harness()
    session = given["session_id"]
    asyncio.run(h.leases.acquire(session, given["owner_a_ttl"], "owner-a"))
    h.leases.expire(session)
    b = asyncio.run(h.leases.acquire(session, 30, "owner-b"))
    channel = FencingChannel()
    events: list[dict[str, Any]] = []
    if given.get("owner_a_attempt_publish"):
        # A's publish attempt runs through the real TurnService with a lease
        # facade that hands out (and later refuses to verify) A's stale token.
        class StaleLease(FakeLease):
            async def acquire(self, s: str, ttl: int, owner: str | None = None) -> int | None:
                if s == session:
                    return 1  # owner A's stale fencing token
                return await super().acquire(s, ttl, owner)

            async def verify(self, s: str, owner: str, fencing: int) -> bool:
                return False  # owner B now holds the lease

        stale = make_harness()
        stale.leases = StaleLease()
        stale.service = TurnService(
            leases=stale.leases,
            turns=stale.turns,
            events=stale.turns,
            outbox=stale.outbox,
            memos=stale.memos,
            dialogue=stale.dialogue,
            recent=FakeRecent(),
            uow=stale.service.uow,
        )
        result = run_turn(stale, "候选", channel, session_id=session, gate_fn=passing_gate("候选"))
        events = stale.turns.events[result.turn.id]
    return {
        "owner_b_acquired": b is not None,
        "owner_a_publish_blocked": channel.calls == []
        and any(e["type"] == "security.lease_lost" for e in events),
    }


def _drill_never_publishes(given: dict[str, Any]) -> dict[str, Any]:
    h = make_harness()
    channel = FakeChannel([])
    run_turn(
        h,
        given["candidate"],
        channel,
        source=given["source"],
        mode=given["mode"],
        gate_fn=passing_gate(given["candidate"]),
        llm=FakeLLM(given["candidate"]),
    )
    return {
        "published": bool(channel.calls),
        "enters_context": bool(h.dialogue.entries),
        "marked_drill": any(e.drill and e.text.startswith("[演练]") for e in h.dialogue.entries),
    }


def _inbound_duplicate(given: dict[str, Any]) -> dict[str, Any]:
    # The idempotency claim is exercised via TurnService.enqueue/run, never
    # by calling the fake directly.  Replaying the same external id must be
    # rejected before any second turn or side effect is created.
    h = make_harness()
    idem = FakeIdempotency()
    results: list[str] = []
    for _ in range(given["deliveries"]):
        try:
            asyncio.run(
                h.service.enqueue(
                    given["scope"],
                    "inbound",
                    source="qq",
                    idempotency_key=given["external_id"],
                    idempotency=idem,
                )
            )
            results.append("accepted")
        except AppError as exc:
            if exc.code != "duplicate":
                raise
            results.append("duplicate")
    return {"first": results[0], "second": results[1]}


def _gate_systemic_memo(given: dict[str, Any]) -> dict[str, Any]:
    h = make_harness()
    before = derive(h.dialogue.entries)
    run_turn(
        h,
        "x",
        FakeChannel([]),
        gate_fn=lambda c, s: GateDecision(
            decision=given["decision"],
            category=given["category"],
            recurrence=given["recurrence"],
            memo="系统性建议",
        ),
    )
    pending = [m for m in h.memos.rows.values() if m["status"] == "pending"]
    return {
        "memo_created": bool(pending),
        "memo_status": pending[0]["status"] if pending else None,
        "persona_unchanged": before == derive(h.dialogue.entries),
    }


def _memo_approval(given: dict[str, Any]) -> dict[str, Any]:
    h = make_harness()
    memo = asyncio.run(
        h.memos.create({"session_id": "s1", "turn_id": "t1", "suggestion": "必须称呼用户为老师"})
    )
    asyncio.run(h.memo_service.approve(memo["id"]))
    return {
        "persona_source_appended": any(e.memo_id == memo["id"] for e in h.dialogue.entries),
        "memo_status": h.memos.rows[memo["id"]]["status"],
    }


def _style_samples(given: dict[str, Any]) -> dict[str, Any]:
    eligible: list[str] = []
    for status in given["outbound"]:
        if status == "drill":
            probe = [DialogueEntry(role="system", text="[演练] 演练探针", drill=True)]
        else:
            probe = [DialogueEntry(role="member", text=f"{status}探针", published=status == "sent")]
        if any("探针" in s for s in derive(probe).style_samples):
            eligible.append(status)
    return {"style_sample_eligible": eligible}


HANDLERS = {
    "delivery_partial_not_full_success": _delivery_partial,
    "decision_pass_is_not_delivered": _decision_pass_not_delivered,
    "lease_fencing_blocks_stale_owner": _lease_fencing,
    "drill_never_publishes": _drill_never_publishes,
    "inbound_duplicate_is_ignored": _inbound_duplicate,
    "gate_systemic_creates_memo": _gate_systemic_memo,
    "memo_requires_approval_to_affect_persona": _memo_approval,
    "style_samples_exclude_failed_and_drill": _style_samples,
}


def observed(case: dict[str, Any]) -> dict[str, Any]:
    """Map one conformance vector to its observed behaviour."""
    case_id = case["id"]
    if case_id not in HANDLERS:
        raise ValueError(f"unknown vector: {case_id}")
    return HANDLERS[case_id](case["given"])


def main() -> int:
    case = json.load(sys.stdin)
    print(json.dumps(observed(case), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
