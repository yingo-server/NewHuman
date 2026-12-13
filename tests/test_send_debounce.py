# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""Segment sending status and busy-batch requeue."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

from newhuman.infra.lease import acquire
from newhuman.runtime.debounce import Debouncer
from newhuman.runtime.pipeline import Pipeline
from newhuman.store.repo import Repo


class _Repo:
    def __init__(self) -> None:
        self.events: list[dict] = []

    def add_security_event(self, gid, ev):
        self.events.append(ev)


def _pipe(repo, send):
    return Pipeline(repo, client=None, post=None, settings=SimpleNamespace(), send=send)


def test_send_segments_returns_only_delivered():
    repo = _Repo()
    sent: list[str] = []

    async def send(gid, text):
        if text == "b":
            raise RuntimeError("boom")
        sent.append(text)

    out = asyncio.run(_pipe(repo, send)._send_segments("g", ["a", "b", "c"]))
    assert out == ["a"]                 # stops at the failed segment
    assert any(e.get("kind") == "send_error" for e in repo.events)


def test_send_segments_all_ok():
    repo = _Repo()
    sent: list[str] = []

    async def send(gid, text):
        sent.append(text)

    out = asyncio.run(_pipe(repo, send)._send_segments("g", ["a", "b"]))
    assert out == ["a", "b"] and sent == ["a", "b"]


def test_send_segments_fenced_when_lease_lost(tmp_path):
    repo = Repo(tmp_path, "default")
    called: list[str] = []

    async def send(gid, text):
        called.append(text)

    # No lease acquired for this session → owner check fails → nothing sent.
    out = asyncio.run(_pipe(repo, send)._send_segments("g", ["a"], owner="not-owner"))
    assert out == [] and called == []


def test_send_segments_allowed_with_held_lease(tmp_path):
    repo = Repo(tmp_path, "default")
    owner = acquire(tmp_path, "default", "g", ttl=60)
    assert owner
    called: list[str] = []

    async def send(gid, text):
        called.append(text)

    out = asyncio.run(_pipe(repo, send)._send_segments("g", ["a"], owner=owner))
    assert out == ["a"] and called == ["a"]


def test_debouncer_requeues_busy_batch():
    calls: list[list[dict]] = []

    async def flush(gid, records):
        calls.append(list(records))
        return {"decision": "busy"} if len(calls) == 1 else {"decision": "ok"}

    async def scenario():
        d = Debouncer(flush, window=0.01)
        d.buffers["g"] = [{"id": "m1"}]
        await d._flush("g")
        # busy → records kept for retry
        assert d.buffers.get("g") == [{"id": "m1"}]
        for t in list(d.tasks.values()):
            t.cancel()
        await asyncio.sleep(0)

    asyncio.run(scenario())
    assert calls == [[{"id": "m1"}]]


def test_debouncer_does_not_requeue_on_success():
    calls: list[list[dict]] = []

    async def flush(gid, records):
        calls.append(list(records))
        return {"decision": "pass"}

    async def scenario():
        d = Debouncer(flush, window=0.01)
        d.buffers["g"] = [{"id": "m1"}]
        await d._flush("g")
        assert not d.buffers.get("g")

    asyncio.run(scenario())
    assert calls == [[{"id": "m1"}]]
