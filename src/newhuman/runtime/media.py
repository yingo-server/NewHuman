# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""Protocol-neutral media normalization.

Inbound attachments are kept as metadata plus an image data URL for the LLM.
No provider-specific object leaks past this module.
"""
from __future__ import annotations

import base64
import ipaddress
import mimetypes
import os
from pathlib import Path
from urllib.parse import urlparse

import httpx

MAX_IMAGE_BYTES = 12 * 1024 * 1024
IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp", "image/gif")

def normalize(kind: str, url: str = "", filename: str = "", mime: str = "",
              size: int = 0) -> dict:
    mime = (mime or mimetypes.guess_type(filename or "")[0] or "").lower()
    if not kind:
        if mime.startswith("image/"):
            kind = "image"
        elif mime.startswith("audio/"):
            kind = "audio"
        elif mime.startswith("video/"):
            kind = "video"
        else:
            kind = "file"
    return {"kind": kind, "url": url, "filename": filename, "mime": mime,
            "size": int(size or 0)}

def is_safe_http(url: str) -> bool:
    try:
        u = urlparse(url)
    except Exception:
        return False
    if u.scheme not in ("http", "https") or not u.hostname:
        return False
    try:
        info = __import__("socket").getaddrinfo(u.hostname, None)
        for item in info:
            ip = ipaddress.ip_address(item[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return False
    except Exception:
        return False
    return True

async def image_data_url(item: dict, root: str | Path | None = None) -> str:
    """Return a data: URL for an image attachment, or '' if unavailable."""
    url = str(item.get("url") or "")
    if url.startswith("data:image/"):
        return url
    raw: bytes | None = None
    if url.startswith("file://"):
        path = Path(url[7:]).resolve()
        allowed = (Path(root).resolve() if root else None)
        if allowed and (path == allowed or allowed in path.parents) and path.is_file() and not path.is_symlink():
            with path.open("rb") as fh:
                raw = fh.read(MAX_IMAGE_BYTES + 1)
            if len(raw) > MAX_IMAGE_BYTES:
                raw = None
    elif url and is_safe_http(url):
        try:
            async with httpx.AsyncClient(timeout=12, follow_redirects=False) as client:
                resp = await client.get(url)
                if resp.status_code == 200 and len(resp.content) <= MAX_IMAGE_BYTES:
                    raw = resp.content
        except Exception:
            raw = None
    if not raw:
        return ""
    mime = item.get("mime") or "image/jpeg"
    if mime not in IMAGE_TYPES:
        mime = "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")

async def collect_images(records: list[dict], limit: int = 6, root: str | Path | None = None) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for rec in records:
        for item in rec.get("media") or []:
            if item.get("kind") != "image":
                continue
            key = str(item.get("url") or "")
            if key and key in seen:
                continue
            seen.add(key)
            uri = await image_data_url(item, root)
            if uri:
                out.append(uri)
            if len(out) >= limit:
                return out
    return out

def label_for(media: list[dict]) -> str:
    if not media:
        return ""
    kinds = {m.get("kind") for m in media}
    if kinds == {"image"}:
        return "[图片]"
    names = {"audio": "[语音]", "video": "[视频]", "file": "[文件]"}
    labels = [names.get(str(m.get("kind")), "[附件]") for m in media if m.get("kind") != "image"]
    if "image" in kinds:
        labels.insert(0, "[图片]")
    return " ".join(labels)
