import asyncio

from newhuman.app import App
from newhuman.settings import Settings


def test_flame_publishes_before_post_audit(data_root, fake_llm):
    fake_llm.say("你闭嘴")
    fake_llm.judge('{"decision":"pass","final_text":"","category":"normal",'
                   '"recurrence":"one_off","reason":"","memo":""}')
    app = App(Settings.from_env())
    app.settings.fast_path_enabled = True
    app.settings.fast_path_modes = "flame"
    app.settings.mode_detection = "auto"
    sent: list[str] = []
    app.sender = lambda gid, text: sent.append(text)
    record = {"id": "m1", "sender_id": "u1", "sender_name": "A", "raw_text": "你他妈闭嘴"}
    result = asyncio.run(app.pipeline.run_chat("g1", [record], publish=True))
    assert result["decision"] == "fast"
    assert sent and result["published"] is True
    asyncio.run(asyncio.sleep(0))


def test_fast_modes_do_not_include_normal():
    from newhuman.runtime.modes import fast_modes
    class S:
        fast_path_enabled = True
        fast_path_modes = "flame,debate"
    assert "normal" not in fast_modes(S())


def test_own_published_includes_fast_status(data_root):
    from newhuman.store.repo import Repo
    repo = Repo(str(data_root), "default")
    repo.ensure_group("g1")
    repo.add_out("g1", "t1", "sent_fast", "chat", [], "raw", "fast reply")
    assert "fast reply" in repo.own_published("g1")
