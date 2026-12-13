from newhuman.infra.lease import acquire, release, renew, owns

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

def test_renew_extends_and_fencing_checks_ownership(tmp_path):
    owner = acquire(tmp_path, "bot", "s1", ttl=60)
    assert owner
    assert owns(tmp_path, "bot", "s1", owner)
    assert renew(tmp_path, "bot", "s1", owner, ttl=60)
    assert not renew(tmp_path, "bot", "s1", "someone-else")
    assert not owns(tmp_path, "bot", "s1", "someone-else")
    release(tmp_path, "bot", "s1", owner)
    assert not owns(tmp_path, "bot", "s1", owner)

def test_expired_lease_fails_fencing(tmp_path):
    owner = acquire(tmp_path, "bot", "s1", ttl=0)
    assert owner
    assert not owns(tmp_path, "bot", "s1", owner)
