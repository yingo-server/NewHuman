from newhuman.infra.lease import acquire, release


def test_lease_is_exclusive_and_reentrant_after_release(tmp_path):
    first = acquire(tmp_path, "bot", "s1", ttl=60)
    assert first
    assert acquire(tmp_path, "bot", "s1", ttl=60) is None
    release(tmp_path, "bot", "s1", first)
    second = acquire(tmp_path, "bot", "s1", ttl=60)
    assert second and second != first


def test_expired_lease_can_be_taken(tmp_path):
    owner = acquire(tmp_path, "bot", "s1", ttl=0)
    assert owner
    assert acquire(tmp_path, "bot", "s1", ttl=60)
