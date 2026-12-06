from __future__ import annotations

import re

from newhuman.domain.events import EventKind, GroupEvent

PREFIX_RE = re.compile(
    r"^\((?P<name>[a-z_]+)(?:,passwd-(?P<password>[^)]+))?\)\s*(?P<body>.*)$",
    re.S,
)

# Sources allowed to issue control commands such as sys_edit.
# Anything else (QQ group messages) is untrusted data only.
TRUSTED_SOURCES = {"cli", "web", "console", "admin"}


class Router:
    def parse(
        self,
        text: str,
        group_id: str,
        sender_id: str,
        metadata: dict | None = None,
        source: str = "qq",
    ) -> GroupEvent:
        meta = dict(metadata or {})
        meta["source"] = source
        raw = text or ""
        match = PREFIX_RE.match(raw)

        # Untrusted source: never honour control prefixes.
        if source not in TRUSTED_SOURCES:
            if match:
                # Someone tried to smuggle a control command through chat.
                meta["control_prefix_attempt"] = match.group("name") or ""
                meta["attempted_password_present"] = bool(match.group("password"))
                body = match.group("body") or ""
                return GroupEvent(
                    kind=EventKind.CHAT_MODE,
                    group_id=group_id,
                    sender_id=sender_id,
                    text=body,
                    metadata=meta,
                )
            return GroupEvent(
                kind=EventKind.CHAT_MODE,
                group_id=group_id,
                sender_id=sender_id,
                text=raw,
                metadata=meta,
            )

        # Trusted source: prefixes are honoured.
        if not match:
            return GroupEvent(
                kind=EventKind.GROUP_MESSAGE,
                group_id=group_id,
                sender_id=sender_id,
                text=raw,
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
            text=raw,
            metadata=meta,
        )
