from __future__ import annotations

from newhuman.domain.events import EventKind, GroupEvent, PostResult
from newhuman.main.simulator import Extractor


def test_router_strips_prefixes():
    from newhuman.runtime.router import Router

    r = Router()
    edit = r.parse("(sys_edit,passwd-secret) make it sharper", "g", "u")
    assert edit.text == "make it sharper"
    assert edit.metadata["provided_password"] == "secret"
    assert "passwd-secret" not in edit.text

    chat = r.parse("(chat_mode) hello", "g", "u")
    assert chat.kind == EventKind.CHAT_MODE
    assert chat.text == "hello"


def test_extractor_removes_simulation_artifacts():
    ev = GroupEvent(kind=EventKind.CHAT_MODE, group_id="g", sender_id="u", text="hi")
    raw = """[Recent group messages]
u: hi
Me: 你好啊
↳ filter: no change"""
    c = Extractor().extract(raw, ev.group_id)
    assert c is not None
    assert c.text == "你好啊"
    assert "↳" not in c.text


def test_extractor_pass_returns_none():
    ev = GroupEvent(kind=EventKind.GROUP_MESSAGE, group_id="g", sender_id="u", text="hi")
    assert Extractor().extract("Me: <pass>", ev.group_id) is None


def test_post_result_refuse_factory():
    r = PostResult.refuse_reason("bad", group_id="g", category="injection")
    assert r.reason == "bad"
    assert r.category == "injection"
