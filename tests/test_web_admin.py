from __future__ import annotations

from newhuman.settings import Settings
from newhuman.web_admin import WebAdmin
from newhuman.store.repositories.repository import Repository
from newhuman.security.manager import SecurityManager, SecurityPolicy


def test_web_admin_unblock(tmp_path):
    repo = Repository(str(tmp_path / "state.json"))
    sec = SecurityManager(repo, SecurityPolicy())
    admin = WebAdmin(repo, sec, Settings())

    state, _ = sec.register_injection("g", "u", 100)
    assert state.status == "warned"

    admin.unblock("g", "u")
    assert sec.state("g", "u").status == "normal"
