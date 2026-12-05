from __future__ import annotations

from newhuman.domain.events import EventKind, GroupEvent
from newhuman.runtime.router import Router


class V11Adapter:
    """OneBot v11 adapter interface. NoneBot2 handles transport in deployment."""

    def __init__(self, router: Router | None = None):
        self.router = router or Router()

    def normalize(self, raw: dict) -> GroupEvent:
        params = raw.get("params", {}) if isinstance(raw, dict) else {}
        group_id = str(params.get("group_id") or raw.get("group_id") or "")
        user_id = str(params.get("user_id") or raw.get("user_id") or "")
        message = params.get("message") or raw.get("message") or ""
        if isinstance(message, list):
            text = "".join(
                str(seg.get("data", {}).get("text", ""))
                for seg in message
                if isinstance(seg, dict) and seg.get("type") == "text"
            )
        else:
            text = str(message)
        mentioned = "at" in str(message) or "[CQ:at" in str(message)
        return self.router.parse(
            text,
            group_id,
            user_id,
            {"protocol": "v11", "mentioned_bot": mentioned},
        )
