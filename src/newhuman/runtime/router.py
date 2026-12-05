from __future__ import annotations

import re

from newhuman.domain.events import EventKind, GroupEvent

PREFIX_RE = re.compile(
    r"^\((?P<name>[a-z_]+)(?:,passwd-(?P<password>[^)]+))?\)\s*(?P<body>.*)$",
    re.S,
)


class Router:
    def parse(
        self,
        text: str,
        group_id: str,
        sender_id: str,
        metadata: dict | None = None,
    ) -> GroupEvent:
        meta = dict(metadata or {})
        match = PREFIX_RE.match(text or "")
        if not match:
            return GroupEvent(
                kind=EventKind.GROUP_MESSAGE,
                group_id=group_id,
                sender_id=sender_id,
                text=text,
                metadata=meta,
            )

        name = match.group("name")
        body = match.group("body") or ""
        password = match.group("password")

        if name == "chat_mode":
            meta.update({"prefix": "chat_mode", "mentioned_bot": bool(meta.get("mentioned_bot", False))})
            return GroupEvent(
                kind=EventKind.CHAT_MODE,
                group_id=group_id,
                sender_id=sender_id,
                text=body,
                metadata=meta,
            )

        if name == "sys_edit":
            meta.update(
                {
                    "prefix": "sys_edit",
                    "provided_password": password or "",
                    "mentioned_bot": bool(meta.get("mentioned_bot", False)),
                }
            )
            return GroupEvent(
                kind=EventKind.EDIT_COMMAND,
                group_id=group_id,
                sender_id=sender_id,
                text=body,
                metadata=meta,
            )

        return GroupEvent(
            kind=EventKind.GROUP_MESSAGE,
            group_id=group_id,
            sender_id=sender_id,
            text=text,
            metadata=meta,
        )
