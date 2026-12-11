from newhuman.infra.db import connect, recent_turns, record_event, record_turn, stats


def test_sqlite_turn_and_event_index(tmp_path):
    turn = {"id": "t1", "ts": 100, "source": "qq", "mode": "flame", "steps": [
        {"kind": "llm", "model": "demo", "usage": {"input_tokens": 12, "output_tokens": 3}, "duration_ms": 40},
        {"kind": "publish", "fast": True},
    ]}
    record_turn(tmp_path, "bot", "g1", turn)
    record_event(tmp_path, "bot", "g1", {"kind": "fast_audit", "action": "warn"})
    s = stats(tmp_path)
    assert s["turns"] == 1 and s["events"] == 1
    assert s["input_tokens"] == 12 and s["output_tokens"] == 3
    assert recent_turns(tmp_path, 5)[0]["turn_id"] == "t1"
    assert connect(tmp_path).execute("SELECT COUNT(*) FROM schema_version").fetchone()[0] == 1
