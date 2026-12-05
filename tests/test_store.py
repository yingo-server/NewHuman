from __future__ import annotations

from newhuman.store.repositories.repository import Repository
from newhuman.domain.events import GroupEvent, EventKind, PublishedMessage, PostResult, Decision


def test_json_repository_roundtrip(tmp_path):
    repo = Repository(str(tmp_path / "state.json"))
    ev = GroupEvent(kind=EventKind.GROUP_MESSAGE, group_id="g", sender_id="u", text="hello")
    repo.save_raw_message(ev)
    repo.append_main_dialogue("g", "operator", "make it brief")
    repo.append_published(PublishedMessage(group_id="g", text="ok"))
    repo.save_decision(PostResult(decision=Decision.PASS, final_text="ok", group_id="g"))

    assert repo.group("g")["chat_memory"][0]["text"] == "hello"
    assert repo.main_dialogue("g")[0]["text"] == "make it brief"
    assert repo.recent_published("g") == ["ok"]
    assert repo.group("g")["post_decisions"][0]["decision"] == "PASS"
