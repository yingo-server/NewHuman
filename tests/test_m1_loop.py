from __future__ import annotations

from newhuman.domain.events import Candidate, Decision, GroupEvent, PostResult
from newhuman.main.simulator import Extractor


def test_router_strips_prefixes():
    from newhuman.runtime.router import Router

    r = Router()
    edit = r.parse("(sys_edit,passwd-secret) make it sharper", "g", "u")
    assert edit.text == "make it sharper"
    assert edit.metadata["authorized"] is True
    assert "passwd-secret" not in edit.text

    chat = r.parse("(chat_mode) hello", "g", "u")
    assert chat.text == "hello"


def test_extractor_removes_simulation_artifacts():
    ev = GroupEvent(kind="chat_mode", group_id="g", sender_id="u", text="hi")
    raw = """[Recent group messages]
u: hi
Me: 你好啊
↳ filter: no change"""
    c = Extractor().extract(raw, ev)
    assert c is not None
    assert c.text == "你好啊"
    assert "↳" not in c.text


def test_extractor_pass_returns_none():
    ev = GroupEvent(kind="chat_mode", group_id="g", sender_id="u", text="hi")
    assert Extractor().extract("Me: <pass>", ev) is None


def test_post_result_decision_enum():
    r = PostResult(decision=Decision.PASS, final_text="ok", group_id="g")
    assert r.decision == Decision.PASS
