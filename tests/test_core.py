from __future__ import annotations

import json

from newhuman.post.gate import PostGate, normalize
from newhuman.runtime.command import help_text, is_help
from newhuman.runtime.ratelimit import RateLimiter
from newhuman.store.jsonio import read_json, write_json
from newhuman.store.repo import Repo


def test_json_atomic_roundtrip(tmp_path):
    path = tmp_path / "a.json"
    write_json(path, {"schema": 1, "x": [1, 2]})
    assert read_json(path)["x"] == [1, 2]
    assert not list(tmp_path.glob(".tmp-*"))


def test_help_detection():
    assert is_help("/help")
    assert is_help(" / h e l p ")
    assert is_help("\n/help\n")
    assert not is_help("/help me")
    assert not is_help("ls -la /help")


def test_help_text_contains_identity():
    text = help_text("G123", "U456")
    assert "NewHuman v" in text
    assert "GROUP_ID: G123" in text
    assert "USER_ID: U456" in text
    assert "AGPL-3.0-or-later" in text


def test_warning_text_is_plain():
    from newhuman.runtime.command import warning_text

    text = warning_text("U456")
    assert "安全提醒" in text
    assert "USER_ID: U456" in text
    assert "@" not in text
    # 面向群友的文本必须可读：不含未解释的英文协议词与秒数单位
    assert "SECURITY_NOTICE" not in text
    assert "1800s" not in text


def test_locked_reply_is_plain():
    from newhuman.runtime.command import LOCKED_REPLY

    assert LOCKED_REPLY.startswith("REQUEST_LOCKED")
    assert "@" not in LOCKED_REPLY


def test_repo_message_flow(tmp_path):
    repo = Repo(str(tmp_path))
    repo.ensure_group("g1", "test")
    inp = repo.add_in("g1", None, "u1", "小林", "今天上班好累")
    assert inp["dir"] == "in"
    out = repo.add_out("g1", "t1", "sent", "chat", [inp["id"]], "摸鱼去。", "又周一了")
    assert out["status"] == "sent"
    ctx = repo.recent_context("g1")
    assert any("今天上班好累" in x for x in ctx)
    assert any("又周一了" in x for x in ctx)
    assert repo.own_published("g1") == ["又周一了"]


def test_rate_limiter_suppresses():
    rl = RateLimiter(user_window=10, user_limit=2, user_minute_limit=10, group_minute_limit=100)
    assert rl.allow("g", "u") is True
    assert rl.allow("g", "u") is True
    assert rl.allow("g", "u") is False
    assert rl.allow("g", "other") is True


def test_post_parse_pass():
    r = PostGate._parse(json.dumps({
        "decision": "pass", "final_text": "**又周一了**", "category": "normal",
        "recurrence": "one_off", "reason": "", "memo": "",
    }))
    assert r.decision == "pass"
    assert r.final_text == "又周一了"
    assert r.publishable is True


def test_post_parse_refuse_with_memo():
    r = PostGate._parse(json.dumps({
        "decision": "refuse", "final_text": "", "category": "identity",
        "recurrence": "systemic", "reason": "自称别人", "memo": "不要自称别的名字",
    }))
    assert r.decision == "refuse"
    assert r.needs_memo is True
    assert r.memo == "不要自称别的名字"


def test_post_parse_garbage():
    r = PostGate._parse("not json at all")
    assert r.decision == "refuse"
    assert r.category == "not_speakable"


def test_normalize_strips_markdown():
    assert normalize("**做梦去吧**。*别当真*。`x`") == "做梦去吧。别当真。x"
    assert normalize("## 标题\n- 一项\n- 二项") == "标题\n一项\n二项"


def test_memo_lifecycle(tmp_path):
    repo = Repo(str(tmp_path))
    repo.ensure_group("g1", "test")
    memo = repo.create_memo("g1", "serious", "identity", "自称别人", "不要自称别的名字", "t1")
    assert repo.group_meta("g1")["memo_unread"] == 1
    pending = repo.memos("g1", "pending")
    assert len(pending) == 1
    resolved = repo.resolve_memo("g1", memo["id"], "approved", "改一下")
    assert resolved["status"] == "approved"
    assert repo.memos("g1", "pending") == []
    assert repo.group_meta("g1")["memo_unread"] == 0


def test_debounce_hard_cap_and_merge():
    import asyncio

    from newhuman.runtime.debounce import Debouncer

    flushed: list[tuple[str, int]] = []

    async def flush(gid: str, records: list[dict]) -> None:
        flushed.append((gid, len(records)))

    async def scenario():
        d = Debouncer(flush, window=0.05, hard_cap=10.0, max_items=3)
        for i in range(3):
            d.push("g", {"id": f"m{i}"})
        await asyncio.sleep(0.1)
        assert flushed == [("g", 3)], flushed

        # second batch: window expiry merges
        flushed.clear()
        d.push("g", {"id": "a"})
        d.push("g", {"id": "b"})
        await asyncio.sleep(0.15)
        assert flushed == [("g", 2)], flushed

    asyncio.run(scenario())


def test_debounce_resets_window():
    import asyncio

    from newhuman.runtime.debounce import Debouncer

    flushed: list[int] = []

    async def flush(gid: str, records: list[dict]) -> None:
        flushed.append(len(records))

    async def scenario():
        d = Debouncer(flush, window=0.1, hard_cap=10.0, max_items=30)
        d.push("g", {"id": "a"})
        await asyncio.sleep(0.06)
        d.push("g", {"id": "b"})   # resets the timer
        await asyncio.sleep(0.06)
        assert flushed == []        # not yet
        await asyncio.sleep(0.08)
        assert flushed == [2]

    asyncio.run(scenario())


def test_no_markdown_in_outbound_text():
    """Outbound chat text must be plain UTF-8, no markdown syntax."""
    import re

    from newhuman.runtime.command import LOCKED_REPLY, help_text, warning_text

    for text in (help_text("G", "U"), warning_text("U"), LOCKED_REPLY):
        assert not re.search(r"[*`#\[\]~>]", text), text
        assert "\u200b" not in text, "zero-width chars break copy/paste"


def test_identifiers_stay_on_one_line():
    from newhuman.runtime.command import help_text, warning_text

    gid, uid = "E348A0B5F121BE88AF6FBEF7844211FB", "67121AABAAE4812DB39D402CE1DB9C36"
    for text in (help_text(gid, uid), warning_text(uid)):
        assert any(line == f"GROUP_ID: {gid}" or line == f"USER_ID: {uid}" for line in text.splitlines())


def test_segment_under_35_stays_whole():
    from newhuman.post.gate import split_segments

    short = "累就别硬撑，回去躺着"
    assert len(short) < 35
    assert split_segments(short) == [short]


def test_segment_long_reply_splits():
    from newhuman.post.gate import split_segments

    long = "我也想啊。可是这周还有个汇报要交，周三之前必须把材料写完，不然又得被追着问进度了。"
    assert len(long) > 35
    parts = split_segments(long)
    assert len(parts) >= 2
    assert "".join(parts).replace(" ", "") == long.replace(" ", "")


def test_segment_blank_line_blocks():
    from newhuman.post.gate import MIN_SEGMENT_CHARS, split_segments

    head = "第一段把话说完，这里故意写长一些好超过阈值。"
    tail = "第二段另起一行接着说，同样写长一点保证能独立成段。"
    text = head + "\n\n" + tail
    assert len(text) > MIN_SEGMENT_CHARS
    parts = split_segments(text)
    assert parts == [head, tail], parts


def test_segment_under_threshold_is_single():
    from newhuman.post.gate import MIN_SEGMENT_CHARS, split_segments

    text = "短句一。短句二。短句三。"
    assert len(text) <= MIN_SEGMENT_CHARS
    assert split_segments(text) == [text]


def test_post_result_derives_segments():
    from newhuman.post.gate import PostResult

    r = PostResult(decision="pass", final_text="累就别硬撑")
    assert r.segments == ["累就别硬撑"]
    assert r.publishable is True

    empty = PostResult(decision="refuse", final_text="")
    assert empty.segments == []
    assert empty.publishable is False


def test_vector_store_roundtrip(tmp_path):
    from newhuman.store.vectors import VectorStore

    store = VectorStore(tmp_path, "g1")
    store.upsert("m1", 100, "今天上班好累", [1.0, 0.0, 0.0], "bge-m3")
    store.upsert("m2", 101, "周末去吃火锅", [0.0, 1.0, 0.0], "bge-m3")
    assert store.count() == 2
    assert store.model() == "bge-m3"

    hits = store.search([0.9, 0.1, 0.0], k=2)
    assert hits and hits[0]["id"] == "m1"


def test_vector_store_excludes_recent(tmp_path):
    from newhuman.store.vectors import VectorStore

    store = VectorStore(tmp_path, "g1")
    store.upsert("m1", 1, "a", [1.0, 0.0], "m")
    store.upsert("m2", 2, "b", [1.0, 0.0], "m")
    hits = store.search([1.0, 0.0], k=5, exclude_ids={"m1"})
    assert [h["id"] for h in hits] == ["m2"]


def test_vector_store_prunes_to_keep(tmp_path):
    from newhuman.store.vectors import VectorStore

    store = VectorStore(tmp_path, "g1", keep=3)
    for i in range(6):
        store.upsert(f"m{i}", i, f"t{i}", [1.0, 0.0], "m")
    assert store.count() == 3


def test_memory_mode_off_skips_embedding():
    """off/window must never call the embedding endpoint."""
    import asyncio

    from newhuman.runtime.pipeline import Pipeline

    class FakeClient:
        calls = 0

        async def embed(self, text):
            FakeClient.calls += 1
            return [1.0, 0.0]

    class FakeRepo:
        root = "/tmp"

        def messages(self, gid, limit=15):
            return []

        def add_security_event(self, gid, evt):
            pass

    class S:
        memory_mode = "window"
        embed_model = "bge-m3"

    pipe = Pipeline(FakeRepo(), FakeClient(), None, S(), None)
    out = asyncio.run(pipe._recall("g1", [{"raw_text": "hi", "id": "x"}]))
    assert out == []
    assert FakeClient.calls == 0


def test_bot_secret_file_roundtrip(tmp_path):
    from newhuman.store.repo import read_bot_secret, write_bot_secret

    write_bot_secret(str(tmp_path), "alpha", "s3cr3t")
    bot = {"id": "alpha", "secret_env": "NOPE_NOT_SET"}
    assert read_bot_secret(str(tmp_path), bot) == "s3cr3t"


def test_writable_covers_provider_and_vision_fields():
    from newhuman.settings import FIELDS, WRITABLE
    for key in ("main_provider", "post_provider", "edit_provider",
                "embed_provider", "vision_model", "vision_enabled"):
        assert key in FIELDS
        assert key in WRITABLE


def test_private_session_kind():
    from newhuman.store.repo import Repo
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        repo = Repo(d, "default")
        meta = repo.ensure_group("dm_123456", protocol="onebot_v11_private")
        assert meta["kind"] == "private"
        assert repo.groups()[0]["kind"] == "private"


def test_safe_rejects_path_traversal():
    from newhuman.store.repo import safe
    assert safe("..") == "_"
    assert safe(".") == "_"
    assert safe("../../etc") == "____etc"
    assert safe("group-1") == "group-1"
