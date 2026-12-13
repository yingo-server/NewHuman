from newhuman.infra.db import connect, recent_turns, record_event, record_message, record_turn, stats


def test_sqlite_turn_and_event_index(tmp_path):
    turn = {"id": "t1", "ts": 100, "source": "qq", "mode": "flame", "steps": [
        {"kind": "llm", "model": "demo", "usage": {"input_tokens": 12, "output_tokens": 3}, "duration_ms": 40},
        {"kind": "publish", "fast": True},
    ]}
    record_turn(tmp_path, "bot", "g1", turn)
    record_event(tmp_path, "bot", "g1", {"kind": "fast_audit", "action": "warn"})
    record_message(tmp_path, "bot", "g1", {"id": "m1", "ts": 101, "dir": "in", "raw_text": "hi"})
    s = stats(tmp_path)
    assert s["turns"] == 1 and s["events"] == 1 and s["messages"] == 1
    assert s["input_tokens"] == 12 and s["output_tokens"] == 3
    assert recent_turns(tmp_path, 5)[0]["turn_id"] == "t1"
    assert connect(tmp_path).execute("SELECT MAX(version) FROM schema_version").fetchone()[0] == 4


def test_idempotency_claim_is_atomic(tmp_path):
    from newhuman.infra.db import claim
    assert claim(tmp_path, "qq:bot", "m1") is True
    assert claim(tmp_path, "qq:bot", "m1") is False


def test_out_of_order_schema_version_still_applies_missing_migration(tmp_path):
    """A stray higher version must not skip an earlier migration.

    Production hit schema_version {1,2,3,10} with 004 never applied, so the
    session_leases table was missing. Connect must fill the gap.
    """
    import sqlite3
    from newhuman.infra.db import db_path, connect, _DB
    root = tmp_path / "oops"
    root.mkdir()
    p = db_path(root)
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE schema_version (version INTEGER NOT NULL)")
    for v in (1, 2, 3, 10):
        c.execute("INSERT INTO schema_version(version) VALUES (?)", (v,))
    c.commit()
    c.close()
    _DB.pop(str(p.resolve()), None)
    conn = connect(root)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "session_leases" in tables
    versions = {r[0] for r in conn.execute("SELECT version FROM schema_version")}
    assert 4 in versions
