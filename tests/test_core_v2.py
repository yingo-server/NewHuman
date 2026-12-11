from newhuman.core.store import BackendStore


def test_v2_sessions_messages_and_idempotency(tmp_path):
    store = BackendStore(tmp_path)
    store.ensure_session("bot", "s1", note="demo")
    a, dup_a = store.append_message("bot", "s1", {"dir": "in", "text": "hi", "platform_id": "m1"})
    b, dup_b = store.append_message("bot", "s1", {"dir": "in", "text": "hi again", "platform_id": "m1"})
    assert dup_a is False and dup_b is True
    assert a["id"] == b["id"]
    assert len(store.messages("bot", "s1")) == 1


def test_v2_persona_versions_are_append_only(tmp_path):
    store = BackendStore(tmp_path)
    assert store.set_persona("bot", "s1", "v1")["version"] == 1
    assert store.set_persona("bot", "s1", "v2")["version"] == 2
    assert store.persona("bot", "s1")["text"] == "v2"
    assert len(store.persona_versions("bot", "s1")) == 2


def test_v2_jobs_are_leased(tmp_path):
    store = BackendStore(tmp_path)
    jid = store.enqueue("audit", {"turn": "t1"})
    job = store.claim_job()
    assert job["id"] == jid and job["payload"]["turn"] == "t1"
    assert store.claim_job() is None
    store.complete_job(jid)
