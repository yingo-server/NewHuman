from __future__ import annotations

from newhuman.logbus import CHANNELS, LogBus, format_line


def test_emit_and_read(tmp_path):
    bus = LogBus(str(tmp_path / "logs"))
    bus.emit("g1", "main", "simulating", brief_len=12)
    bus.emit("g1", "post", "PASS", final="ok")
    bus.emit("g2", "security", "injection", level="WARN", user="u1")

    assert sorted(bus.groups()) == ["g1", "g2"]
    mixed = bus.read(limit=10)
    assert len(mixed) == 3


def test_group_filter(tmp_path):
    bus = LogBus(str(tmp_path / "logs"))
    bus.emit("g1", "main", "a")
    bus.emit("g2", "main", "b")
    assert len(bus.read(group_id="g1")) == 1
    assert bus.read(group_id="g1")[0]["msg"] == "a"


def test_channel_filter(tmp_path):
    bus = LogBus(str(tmp_path / "logs"))
    bus.emit("g1", "main", "a")
    bus.emit("g1", "post", "b")
    only_post = bus.read(channel="post")
    assert len(only_post) == 1
    assert only_post[0]["msg"] == "b"


def test_format_line_prefixes():
    line = format_line(
        {"ts": "10:00:00", "group": "g1", "channel": "main", "level": "INFO", "msg": "x", "k": "v"}
    )
    assert "[MAIN]" in line
    assert "g1" in line
    assert "k=v" in line


def test_format_line_post_channel():
    line = format_line({"ts": "t", "group": "g", "channel": "post", "msg": "PASS"})
    assert "[POST]" in line


def test_unknown_channel_falls_back(tmp_path):
    bus = LogBus(str(tmp_path / "logs"))
    bus.emit("g1", "nonsense", "x")
    assert bus.read()[0]["channel"] == "system"


def test_clear(tmp_path):
    bus = LogBus(str(tmp_path / "logs"))
    bus.emit("g1", "main", "x")
    assert bus.clear("g1") is True
    assert bus.read(group_id="g1") == []


def test_channels_known():
    assert "main" in CHANNELS
    assert "post" in CHANNELS
    assert "security" in CHANNELS
