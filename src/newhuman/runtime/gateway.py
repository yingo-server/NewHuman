# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""Protocol gateway.

Adapters normalize their event into InboundEvent and call Gateway.ingest().
Business code never knows whether the source was QQ official or OneBot v11.
Media is normalized here; outbound rich media has an explicit seam for the
future upload/file_info flow.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from newhuman.runtime.media import normalize

@dataclass
class InboundEvent:
    bot_id: str
    group_id: str
    sender_id: str
    sender_name: str
    text: str = ""
    media: list[dict] = field(default_factory=list)
    mentioned: bool = False
    protocol: str = "qq"
    respond: bool = True
    external_id: str = ""

class Gateway:
    @staticmethod
    async def ingest(app, event: InboundEvent) -> dict | None:
        return await app.incoming(
            group_id=event.group_id,
            sender_id=event.sender_id,
            sender_name=event.sender_name,
            text=event.text,
            mentioned=event.mentioned,
            protocol=event.protocol,
            media=event.media,
            respond=event.respond,
            external_id=event.external_id,
        )

    @staticmethod
    def official_media(message) -> list[dict]:
        out = []
        for a in getattr(message, "attachments", []) or []:
            ctype = str(getattr(a, "content_type", "") or "")
            kind = "image" if ctype.startswith("image/") else (
                "audio" if ctype.startswith("audio/") else (
                    "video" if ctype.startswith("video/") else "file"))
            out.append(normalize(kind, url=str(getattr(a, "url", "") or ""),
                                 filename=str(getattr(a, "filename", "") or ""),
                                 mime=ctype, size=int(getattr(a, "size", 0) or 0)))
        return out

    @staticmethod
    def onebot_media(event) -> list[dict]:
        out = []
        for seg in getattr(event, "message", []) or []:
            kind = getattr(seg, "type", "")
            d = getattr(seg, "data", {}) or {}
            if kind == "image":
                out.append(normalize("image", url=d.get("url") or "",
                                     filename=d.get("file") or "", mime=""))
            elif kind in {"record", "video"}:
                out.append(normalize(kind, url=d.get("url") or "",
                                     filename=d.get("file") or "",
                                     size=int(d.get("file_size") or d.get("size") or 0)))
            elif kind == "file":
                out.append(normalize("file", url=d.get("url") or "",
                                     filename=d.get("file_name") or d.get("name") or d.get("file") or "",
                                     size=int(d.get("file_size") or d.get("size") or 0)))
        return out

    @staticmethod
    async def send_media_stub(*_args, **_kwargs) -> None:
        """Reserved seam for QQ file_info / OneBot file uploads."""
        raise NotImplementedError("rich-media outbound is not enabled yet")

@dataclass
class OutboundMedia:
    kind: str
    filename: str
    mime: str = ""
    size: int = 0
    file_info: str = ""       # QQ official file_info after upload
    url: str = ""             # OneBot local/CDN url

def chunk_ranges(size: int, chunk_size: int = 4 * 1024 * 1024) -> list[tuple[int, int]]:
    """Offsets for QQ official chunked upload (preliminary, no network I/O)."""
    size = max(0, int(size))
    chunk_size = max(1, int(chunk_size))
    return [(start, min(size, start + chunk_size)) for start in range(0, size, chunk_size)]
