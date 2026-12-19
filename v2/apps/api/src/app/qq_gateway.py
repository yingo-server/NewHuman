"""QQ official gateway: botpy WebSocket events → v2 inbound webhook.

Reads QQ credentials + channel from the DB-backed settings (editable in the
WebUI) and forwards group @-mentions to ``/api/v1/inbound/qq_official`` on the
local API with the app secret as the Bearer token.  The passive ``msg_id`` is
stored by that endpoint so outbound replies can use the passive window.
"""

from __future__ import annotations

import asyncio
import os
import sys
from typing import Any

import httpx

from app.adapters.db.repositories import SQLSettingRepository
from app.core.config import get_settings
from app.core.db import Database
from app.core.logging import configure_logging, get_logger
from app.core.security import Cipher
from app.services.settings import load_runtime_settings

log = get_logger("qq_gateway")

DEFAULT_INBOUND_URL = "http://127.0.0.1:3010/api/v1/inbound/qq_official"


async def load_gateway_config() -> dict[str, Any]:
    cfg = get_settings()
    db = Database(cfg)
    try:
        async with db.sessionmaker() as session:
            return await load_runtime_settings(SQLSettingRepository(session), Cipher(cfg))
    finally:
        await db.close()


def make_client(app_secret: str, inbound_url: str) -> Any:
    """Build the botpy client class instance (imported lazily for testability)."""
    import botpy
    from botpy.message import GroupMessage

    class QQGatewayClient(botpy.Client):
        def __init__(self) -> None:
            super().__init__(intents=botpy.Intents(public_messages=True))
            self._inbound_http = httpx.AsyncClient(timeout=20)

        async def on_ready(self) -> None:
            log.info("qq_gateway_ready")

        async def on_group_at_message_create(self, message: GroupMessage) -> None:
            group_openid = str(getattr(message, "group_openid", "") or "")
            author = getattr(message, "author", None)
            member_openid = str(getattr(author, "member_openid", "") or "")
            content = str(getattr(message, "content", "") or "").strip()
            msg_id = str(getattr(message, "id", "") or "")
            if not group_openid or not content:
                return
            payload = {
                "group_openid": group_openid,
                "member_openid": member_openid,
                "content": content,
                "msg_id": msg_id,
            }
            try:
                response = await self._inbound_http.post(
                    inbound_url,
                    json=payload,
                    headers={"Authorization": f"Bearer {app_secret}"},
                )
                log.info(
                    "qq_inbound_forwarded",
                    status=response.status_code,
                    group_tail=group_openid[-6:],
                )
            except Exception as exc:  # noqa: BLE001 - gateway must keep running
                log.error("qq_inbound_forward_failed", error=type(exc).__name__)

    return QQGatewayClient()


async def arun() -> int:
    cfg = get_settings()
    import logging as _logging

    configure_logging(getattr(_logging, cfg.log_level.upper(), _logging.INFO))
    inbound_url = os.getenv("NEWHUMAN_QQ_INBOUND_URL", DEFAULT_INBOUND_URL)
    settings = await load_gateway_config()
    app_id = str(settings.get("qq_app_id") or "")
    app_secret = str(settings.get("qq_app_secret") or "")
    channel = str(settings.get("channel") or "outbox")
    if channel != "qq_official" or not app_id or not app_secret:
        log.warning(
            "qq_gateway_disabled",
            channel=channel,
            has_app_id=bool(app_id),
            has_secret=bool(app_secret),
        )
        return 1
    client = make_client(app_secret, inbound_url)
    log.info("qq_gateway_starting", app_id=app_id, inbound_url=inbound_url)
    await client.start(appid=app_id, secret=app_secret)
    return 0


def main(argv: Any = None) -> int:
    return asyncio.run(arun())


if __name__ == "__main__":
    sys.exit(main())
