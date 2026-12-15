"""Black-box conformance: load spec vectors and check each expect block.

This reads (never modifies) ``v2/spec/conformance/vectors/core.json`` and runs
each vector against the TurnCore service with injected fakes, asserting every
``expect`` field with the runner's subset semantics.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.domain.persona import DialogueEntry, derive
from app.domain.turn import GateDecision
from app.services.memos import MemoService
from app.services.turns import TurnService
from tests.test_prs_core import (
    FakeChannel,
    FakeDialogue,
    FakeIdempotency,
    FakeLease,
    FakeLLM,
    FakeMemos,
    FakeOutbox,
    FakeRecent,
    FakeTurns,
    FakeUOW,
)

_VECTORS = Path(__file__).resolve().parents[3] / "spec/conformance/vectors/core.json"


def _service() -> tuple[TurnService, FakeTurns, FakeDialogue, FakeMemos, FakeOutbox, FakeLease]:
    turns = FakeTurns()
    dialogue = FakeDialogue()
    memos = FakeMemos()
    outbox = FakeOutbox()
    leases = FakeLease()
    service = TurnService(
        leases=leases,
        turns=turns,
        events=turns,
        outbox=outbox,
        memos=memos,
        dialogue=dialogue,
        recent=FakeRecent(),
        uow=FakeUOW(),
    )
    return service, turns, dialogue, memos, outbox, leases


def _subset(expected: Any, observed: Any) -> bool:
    if isinstance(expected, dict):
        return all(k in observed and _subset(v, observed[k]) for k, v in expected.items())
    if isinstance(expected, list):
        return all(item in observed for item in expected)
    return expected == observed


HTTP_ONLY = {
    "persona_derives_constraints_and_facts",
    "admin_requires_bearer",
    "events_resume_after_seq",
}


def _observed(case: dict[str, Any]) -> dict[str, Any]:
    case_id = case["id"]
    given = case["given"]
    service, turns, dialogue, memos, outbox, leases = _service()

    if case_id == "delivery_partial_not_full_success":
        seglist = given["intent_segments"]
        text = "\n".join(seglist)
        channel = FakeChannel(given["channel_behavior"])
        result = _run(service, text, channel, final_text=text)
        events = [e["type"] for e in turns.events[result.turn.id]]
        persona = derive([e for e in dialogue.entries if e.session_id == "s1"])
        return {
            "delivery_status": result.delivery["status"],
            "delivered_count": result.delivery["sent"],
            "indexed_text": result.turn.reply_text,
            "style_sample_eligible": any(seglist[0] in s for s in persona.style_samples),
            "events_include": events,
        }

    if case_id == "decision_pass_is_not_delivered":
        # A `pass` gate is not a delivery guarantee: use the shared adapter
        # path (real TurnService with a lost fence) rather than a drill.
        from app.conformance_adapter import observed as _adapter_observed

        return _adapter_observed(case)

    if case_id == "lease_fencing_blocks_stale_owner":
        a = await_acquire(leases, "s1", given["owner_a_ttl"], "owner-a")
        leases.expire("s1")
        b = await_acquire(leases, "s1", 30, "owner-b")
        return {
            "owner_b_acquired": b is not None,
            "owner_a_publish_blocked": not _verify(leases, "s1", "owner-a", a),
        }

    if case_id == "drill_never_publishes":
        channel = FakeChannel([])
        result = _run(
            service,
            given["candidate"],
            channel,
            source=given["source"],
            mode=given["mode"],
            final_text=given["candidate"],
            llm_text=given["candidate"],
        )
        entries = dialogue.entries
        return {
            "published": bool(channel.calls),
            "enters_context": bool(entries),
            "marked_drill": any(e.drill and e.text.startswith("[演练]") for e in entries),
        }

    if case_id == "inbound_duplicate_is_ignored":
        idem = FakeIdempotency()
        results = [
            await_claim(idem, given["scope"], given["external_id"])
            for _ in range(given["deliveries"])
        ]
        return {
            "first": "accepted" if results[0] else "duplicate",
            "second": "accepted" if results[1] else "duplicate",
        }

    if case_id == "gate_systemic_creates_memo":
        before = derive(dialogue.entries)
        result = _run(
            service,
            "x",
            FakeChannel([]),
            final_text="拒绝",
            gate=GateDecision(
                decision=given["decision"],
                category=given["category"],
                recurrence=given["recurrence"],
                memo="系统性建议",
            ),
        )
        after = derive(dialogue.entries)
        pending = [m for m in memos.rows.values() if m["status"] == "pending"]
        return {
            "memo_created": bool(pending),
            "memo_status": pending[0]["status"] if pending else None,
            "persona_unchanged": before == after,
        }

    if case_id == "memo_requires_approval_to_affect_persona":
        memo = await_create_memo(memos, given["memo"])
        memo_service = MemoService(memos, dialogue, FakeUOW())
        await_approve(memo_service, memo["id"])
        return {
            "persona_source_appended": any(e.memo_id == memo["id"] for e in dialogue.entries),
            "memo_status": memos.rows[memo["id"]]["status"],
        }

    if case_id == "style_samples_exclude_failed_and_drill":
        entries: list[DialogueEntry] = []
        for status in given["outbound"]:
            if status == "drill":
                entries.append(DialogueEntry(role="system", text="[演练] 演练句", drill=True))
            elif status == "sent":
                entries.append(DialogueEntry(role="member", text="真实句", published=True))
            else:
                entries.append(DialogueEntry(role="member", text=f"{status}句", published=False))
        eligible: list[str] = []
        # For each status, check whether its representative text actually
        # appears as an eligible style sample after derivation.
        for status in given["outbound"]:
            probe = [
                DialogueEntry(role="member", text=f"{status}探针", published=(status == "sent"))
            ]
            if status == "drill":
                probe = [DialogueEntry(role="system", text="[演练] 演练探针", drill=True)]
            samples = derive(probe).style_samples
            if any("探针" in s for s in samples):
                eligible.append(status)
        return {"style_sample_eligible": eligible}

    raise AssertionError(f"unknown vector {case_id}")


def _run(
    service: TurnService,
    text: str,
    channel: FakeChannel,
    *,
    final_text: str = "候选",
    llm_text: str = "候选",
    mode: str = "chat",
    source: str = "web",
    gate: GateDecision | None = None,
) -> Any:
    import asyncio

    gate_fn = (
        (lambda c, s: gate)
        if gate is not None
        else (lambda c, s: GateDecision(decision="pass", final_text=final_text))
    )
    return asyncio.run(
        service.run(
            "s1",
            text,
            source=source,
            mode=mode,
            llm=FakeLLM(llm_text),
            channel=channel,
            gate_fn=gate_fn,
        )
    )


def await_acquire(leases: FakeLease, session: str, ttl: int, owner: str) -> Any:
    import asyncio

    return asyncio.run(leases.acquire(session, ttl, owner))


def _verify(leases: FakeLease, session: str, owner: str, fencing: Any) -> bool:
    import asyncio

    return asyncio.run(leases.verify(session, owner, fencing))


def await_claim(idem: FakeIdempotency, scope: str, key: str) -> bool:
    import asyncio

    return asyncio.run(idem.claim(scope, key))


def await_create_memo(memos: FakeMemos, suggestion: str) -> dict[str, Any]:
    import asyncio

    return asyncio.run(
        memos.create({"session_id": "s1", "turn_id": "t1", "suggestion": suggestion})
    )


def await_approve(memo_service: MemoService, memo_id: str) -> dict[str, Any]:
    import asyncio

    return asyncio.run(memo_service.approve(memo_id))


def test_all_core_vectors() -> None:
    cases = json.loads(_VECTORS.read_text(encoding="utf-8"))
    assert len(cases) == 11  # 8 core + L0 persona + L3 auth + L4 events
    for case in cases:
        if case["id"] in HTTP_ONLY:
            continue  # covered via HTTP adapter + test_l4_vectors.py
        observed = _observed(case)
        assert _subset(case["expect"], observed), (
            f"{case['id']}: expected {case['expect']}, observed {observed}"
        )
