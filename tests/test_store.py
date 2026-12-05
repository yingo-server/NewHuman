from __future__ import annotations

from newhuman.store.db import make_engine
from newhuman.store.repositories.repository import Repository
from newhuman.domain.events import GroupEvent, EventKind


def test_repository_roundtrip(tmp_path):
    engine, Session = make_engine(str(tmp_path / "test.db"))
    repo = Repository(Session())
    ev = GroupEvent(kind=EventKind.GROUP_MESSAGE, group_id="g", sender_id="u", text="hello")
    repo.save_raw_message(ev)
    assert Session().query(__import__("newhuman.store.db", fromlist=["RawMessageRow"]).RawMessageRow).count() == 1
