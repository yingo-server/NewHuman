"""Pure media domain helpers (RFC-0002 extension foundation)."""

from __future__ import annotations

import ipaddress
import re
from enum import StrEnum
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field


class MediaKind(StrEnum):
    image = "image"
    sticker = "sticker"
    file = "file"
    unknown = "unknown"


class StickerHint(BaseModel):
    """Explainable evidence used to classify a media item as a sticker."""

    model_config = ConfigDict(frozen=True)

    gif: bool = False
    filename: bool = False
    aspect: bool = False
    mime: bool = False

    @property
    def matched(self) -> bool:
        return any((self.gif, self.filename, self.aspect, self.mime))

    def reasons(self) -> list[str]:
        return [key for key, value in self.model_dump().items() if value]


_STICKER_NAME = re.compile(r"sticker|emoji|表情|贴纸", re.IGNORECASE)
_SAFE_SCHEMES = {"http", "https"}


def sticker_hint(
    mime: str = "",
    filename: str = "",
    width: int | None = None,
    height: int | None = None,
) -> StickerHint:
    """Return explainable sticker evidence (explicit name > mime > aspect)."""
    lowered = (mime or "").lower()
    gif = lowered == "image/gif"
    name = bool(_STICKER_NAME.search(filename or ""))
    aspect = bool(width and height and width > 0 and height > 0 and 0.6 <= width / height <= 1.6)
    return StickerHint(gif=gif, filename=name, aspect=aspect, mime="sticker" in lowered)


def classify_media(
    url: str,
    mime: str = "",
    filename: str = "",
    *,
    width: int | None = None,
    height: int | None = None,
) -> MediaKind:
    """Classify by explicit declaration > mime > filename > aspect ratio."""
    hint = sticker_hint(mime, filename, width, height)
    if "sticker" in mime.lower() or hint.mime:
        return MediaKind.sticker
    suffix = urlparse(url).path.rsplit(".", 1)[-1].lower()
    if hint.filename or hint.gif or suffix == "gif":
        return MediaKind.sticker
    lowered = (mime or "").lower()
    if lowered.startswith("image/"):
        return MediaKind.image
    suffix = urlparse(url).path.rsplit(".", 1)[-1].lower()
    if suffix in {"png", "jpg", "jpeg", "webp", "bmp", "gif"}:
        return MediaKind.image
    if mime or suffix:
        return MediaKind.file
    return MediaKind.unknown


_BLOCKED_HOSTNAMES = frozenset(
    {"localhost", "localhost.localdomain", "metadata", "metadata.google.internal"}
)


def _is_blocked_host(host: str) -> bool:
    """Return True for loopback/private/link-local/metadata hosts (RFC-0002 M6).

    DNS resolution is deliberately not performed: a hostname that is a
    numeric literal is checked with ``ipaddress`` and well-known local or
    metadata names are rejected literally.  This avoids DNS rebinding and
    SSRF into the private network while keeping the check dependency-free.
    """
    lowered = host.strip().rstrip(".").lower()
    if not lowered:
        return True
    if lowered in _BLOCKED_HOSTNAMES or lowered.endswith(".localhost"):
        return True
    # Bracketed IPv6 (as it appears in netloc) and bare addresses.
    candidate = lowered[1:-1] if lowered.startswith("[") and lowered.endswith("]") else lowered
    try:
        address = ipaddress.ip_address(candidate)
    except ValueError:
        return False
    return bool(
        address.is_loopback
        or address.is_private
        or address.is_link_local
        or address.is_unspecified
        or address.is_reserved
        or address.is_multicast
    )


def is_valid_media_url(url: str) -> bool:
    """RFC-0002 M6: absolute http(s) URL with a non-private host."""
    parsed = urlparse((url or "").strip())
    if parsed.scheme not in _SAFE_SCHEMES or not parsed.netloc:
        return False
    return not _is_blocked_host(parsed.hostname or "")


def is_vision_capable(model_ref: Any = None, capabilities: Any = None) -> bool:
    """Pure capability check; no provider or registry dependency.

    Accepts a string model ref, a mapping with ``capabilities``/``vision``
    keys, or an explicit capability collection.
    """
    values: list[Any] = []
    if capabilities is not None:
        values.append(capabilities)
    if model_ref is not None:
        if isinstance(model_ref, str):
            values.append(model_ref)
        elif isinstance(model_ref, dict):
            values.extend([model_ref.get("capabilities"), model_ref.get("vision")])
        elif isinstance(model_ref, BaseModel):
            values.extend(
                [getattr(model_ref, "capabilities", None), getattr(model_ref, "vision", None)]
            )
        else:
            values.extend(
                [getattr(model_ref, "capabilities", None), getattr(model_ref, "vision", None)]
            )
    for value in values:
        if value is None:
            continue
        if isinstance(value, bool):
            if value:
                return True
            continue
        if isinstance(value, str):
            if value.strip().lower() in {"vision", "image", "multimodal"}:
                return True
            continue
        if isinstance(value, dict):
            if any(
                is_vision_capable(capabilities=key) for key, enabled in value.items() if enabled
            ):
                return True
        else:
            try:
                for item in value:
                    if is_vision_capable(capabilities=item):
                        return True
            except TypeError:
                continue
    return False


class MediaPayload(BaseModel):
    """Validated registration payload for POST /api/v1/media."""

    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=1, max_length=200)
    url: str = Field(min_length=1)
    mime: str | None = None
    filename: str | None = None
    message_id: str | None = None
    kind: MediaKind | None = None
    width: int | None = Field(default=None, ge=1)
    height: int | None = Field(default=None, ge=1)
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-fA-F]{64}$")
    meta: dict[str, Any] = Field(default_factory=dict)
