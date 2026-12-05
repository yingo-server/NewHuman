from __future__ import annotations

from typing import Callable

from newhuman.domain.events import GroupEvent
from newhuman.runtime.router import Router


class OfficialAdapter:
    """QQ official protocol adapter interface backed by qq-botpy."""

    def __init__(self, router: Router | None = None):
        self.router = router or Router()

    def normalize(self, event) -> GroupEvent:
        """Convert a qq-botpy GROUP_AT_MESSAGE_CREATE-like event."""
        group_id = ""
        user_id = ""
        text = ""
        try:
            msg = event.msg
            group_id = str(getattr(msg, "group_id", "") or "")
            user_id = str(getattr(getattr(msg, "author", None), "id", "") or "")
            content = getattr(msg, "content", "") or ""
            text = str(content)
        except Exception:
            pass
        return self.router.parse(text, group_id, user_id, {"protocol": "official", "raw": event})

    def attach(self, handler: Callable[[GroupEvent], object]) -> None:
        self._handler = handler
