# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
from __future__ import annotations

from typing import Any

from newhuman.core.store import BackendStore
from newhuman.infra.db import stats
from newhuman.settings import Settings


class Backend:
    """Single service facade for API, CLI and adapters."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.store = BackendStore(settings.data_root)

    # sessions/messages
    def ensure_session(self, bot_id: str, session_id: str, **kw: Any) -> dict:
        return self.store.ensure_session(bot_id, session_id, **kw)

    def send(self, bot_id: str, session_id: str, rec: dict) -> tuple[dict, bool]:
        return self.store.append_message(bot_id, session_id, rec)

    def history(self, bot_id: str, session_id: str, limit: int = 100) -> list[dict]:
        return self.store.messages(bot_id, session_id, limit)

    # config roots
    def profiles(self) -> dict:
        data = self.settings.load_profiles()
        return {"active": data.get("active", "default"), "profiles": data.get("profiles", {})}

    def profile_use(self, name: str) -> dict:
        return self.settings.apply_profile(name)

    def diagnostics(self) -> dict:
        from newhuman.version import VERSION_DISPLAY, __version__
        return {"version": __version__, "display": VERSION_DISPLAY, "db": stats(self.settings.data_root)}

    # personas/memos/jobs/audit
    def persona(self, bot_id: str, session_id: str) -> dict | None:
        return self.store.persona(bot_id, session_id)

    def set_persona(self, bot_id: str, session_id: str, text: str) -> dict:
        out = self.store.set_persona(bot_id, session_id, text)
        self.store.audit("api", "persona.update", f"{bot_id}/{session_id}", after=out)
        return out

    def memos(self, bot_id: str = "", session_id: str = "") -> list[dict]:
        return self.store.memos(bot_id, session_id)

    def audit(self, limit: int = 100) -> list[dict]:
        return self.store.audit_log(limit)

def migrate_legacy(settings: Settings) -> dict:
    """One-shot import of the existing JSON store into the v2 SQLite tables."""
    import json
    from newhuman.store.repo import iter_bot_repos

    backend = Backend(settings)
    sessions = messages = turns = 0
    for bot_id, repo in iter_bot_repos(settings.data_root):
        for gid in repo.group_ids():
            backend.ensure_session(bot_id, gid, protocol="qq_official")
            sessions += 1
            for rec in repo.messages(gid, 100000):
                backend.store.append_message(bot_id, gid, rec)
                messages += 1
            for path in sorted(repo.gdir(gid).glob("debug-*.json")):
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                except Exception:
                    continue
                for turn in data.get("turns", []):
                    turn["bot_id"] = bot_id
                    turn["session_id"] = gid
                    backend.store.record_turn(turn)
                    turns += 1
    backend.store.audit("cli", "migrate.legacy", "data", after={"sessions": sessions, "messages": messages, "turns": turns})
    return {"sessions": sessions, "messages": messages, "turns": turns}
