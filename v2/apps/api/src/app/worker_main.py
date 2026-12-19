"""Standalone worker entrypoint: ``python -m app.worker_main``.

Uses the same LLM/channel factories as the API process (app.main), owns its
own Database/sessionmaker, and runs until SIGTERM/SIGINT arrives.
"""

from __future__ import annotations

import asyncio
import signal
import sys
from typing import Any

from app.core.config import Settings, get_settings
from app.core.db import Database
from app.core.logging import configure_logging, get_logger
from app.core.security import Cipher
from app.factories import build_channel_factory, build_llm_factory
from app.worker import WorkerLoop

log = get_logger("worker_main")


class _AppStub:
    """Minimal FastAPI-shaped object needed by the shared LLM factory."""

    def __init__(self, settings: Settings) -> None:
        self.state = type("State", (), {"settings": settings, "cipher": Cipher(settings)})()


async def build_worker(settings: Settings | None = None) -> tuple[Database, WorkerLoop]:
    """Construct a standalone worker from settings — no FastAPI app required."""
    cfg = settings or get_settings()
    db = Database(cfg)
    app = _AppStub(cfg)
    return db, WorkerLoop(
        cfg,
        db.sessionmaker,
        await build_llm_factory(app, db),  # type: ignore[arg-type]
        await build_channel_factory(cfg, db.sessionmaker, app.state.cipher),
    )


async def arun(settings: Settings | None = None) -> int:
    cfg = settings or get_settings()
    import logging as _logging

    configure_logging(getattr(_logging, cfg.log_level.upper(), _logging.INFO))
    db, worker = await build_worker(cfg)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, stop.set)
        except (NotImplementedError, RuntimeError):
            # Non-main thread / platforms without signal handlers.
            pass
    task = asyncio.create_task(worker._run(), name="newhuman-worker-standalone")
    log.info("worker_started", database=db.engine.url.render_as_string(hide_password=True))
    try:
        await stop.wait()
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        await db.close()
        log.info("worker_stopped")
    return 0


def main(argv: Any = None) -> int:
    return asyncio.run(arun())


if __name__ == "__main__":
    sys.exit(main())
