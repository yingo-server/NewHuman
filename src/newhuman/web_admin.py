from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from newhuman.domain.events import GroupEvent
from newhuman.runtime.router import Router


class WebAdmin:
    """Minimal WebUI data API. No web framework dependency: returns JSON dictionaries."""

    def __init__(self, repository, security, settings):
        self.repository = repository
        self.security = security
        self.settings = settings
        self.router = Router()

    def overview(self) -> dict[str, Any]:
        data = self.repository._read()
        groups = data.get("groups", {})
        return {
            "groups": list(groups.keys()),
            "security": {
                gid: g.get("security_states", {})
                for gid, g in groups.items()
            },
        }

    def group(self, group_id: str) -> dict[str, Any]:
        g = self.repository.group(group_id)
        return {
            "main_dialogue": g.get("main_dialogue", []),
            "published": g.get("published", []),
            "post_decisions": g.get("post_decisions", []),
            "security_states": g.get("security_states", {}),
        }

    def unblock(self, group_id: str, user_id: str) -> bool:
        self.security.unblock(group_id, user_id)
        return True

    def simulate(self, text: str, group_id: str, sender_id: str = "web-admin") -> dict[str, Any]:
        event = self.router.parse(f"(chat_mode) {text}", group_id, sender_id)
        from newhuman.app import App

        app = App(self.settings)
        result = app.handle_event(event)
        return {"ok": True, "result": result.model_dump() if hasattr(result, "model_dump") else str(result)}
