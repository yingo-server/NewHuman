from __future__ import annotations

from newhuman.runtime.router import Router


class OfficialAdapter:
    """QQ official protocol adapter interface backed by qq-botpy events."""

    def __init__(self, router: Router | None = None):
        self.router = router or Router()

    def normalize(self, event) -> "GroupEvent":
        from newhuman.domain.events import GroupEvent

        try:
            msg = event.msg
            group_id = str(getattr(msg, "group_id", "") or "")
            user_id = str(getattr(getattr(msg, "author", None), "id", "") or "")
            text = str(getattr(msg, "content", "") or "")
        except Exception:
            group_id = user_id = text = ""
        return self.router.parse(
            text,
            group_id,
            user_id,
            {"protocol": "official"},
        )
