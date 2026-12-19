"""Outbound channel kind routing (group vs private) and error sanitisation."""

from __future__ import annotations

import asyncio

from app.domain.turn import GateDecision
from app.services.dispatcher import send_with_kind
from tests.test_prs_core import FakeChannel, make_harness, run_turn


class KindChannel:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str]] = []

    async def send(self, session_id: str, text: str, *, kind: str = "group") -> None:
        self.calls.append((session_id, text, kind))


def test_send_with_kind_passes_kind_to_onebot_like_channel() -> None:
    ch = KindChannel()
    asyncio.run(send_with_kind(ch, "u1", "hello", "private"))
    assert ch.calls == [("u1", "hello", "private")]


def test_send_with_kind_falls_back_for_positional_channels() -> None:
    ch = FakeChannel([])
    asyncio.run(send_with_kind(ch, "g1", "hello", "group"))
    assert ch.calls == [("g1", "hello")]


async def test_turn_passes_session_kind_to_channel() -> None:
    h = make_harness()
    ch = KindChannel()
    await run_turn(
        h,
        "hi",
        ch,
        gate_fn=lambda c, s: GateDecision(decision="pass", final_text="好的", usage={}),
        session_kind="private",
    )
    assert ch.calls and ch.calls[0][2] == "private"


async def test_channel_error_text_is_sanitised_in_events() -> None:
    h = make_harness()
    ch = FakeChannel(["error"])
    result = await run_turn(
        h,
        "hi",
        ch,
        gate_fn=lambda c, s: GateDecision(decision="pass", final_text="好的", usage={}),
    )
    events = h.turns.events[result.turn.id]
    attempted = [e for e in events if e["type"] == "delivery.attempted"]
    assert attempted and attempted[0]["payload"]["error"] == "channel_error: RuntimeError"
    assert "segment 0 failed" not in str(events)
