"""Application composition root.

The outbox dispatcher (P5) is the only component that touches a channel from
the worker path: TurnService enqueues pending rows, the dispatcher retries
them idempotently.  The shared factories keep the API process and the
standalone worker on identical LLM/channel construction code.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import router as v1_router
from app.core.config import Settings, get_settings
from app.core.db import Database
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.security import Cipher
from app.factories import build_channel_factory, build_llm_factory
from app.worker import WorkerLoop

log = get_logger("app")


def _redact_db_url(url: str) -> str:
    """Hide credentials before a database URL reaches the logs."""
    from urllib.parse import urlsplit, urlunsplit

    try:
        parts = urlsplit(url)
        netloc = parts.hostname or ""
        if parts.port:
            netloc = f"{netloc}:{parts.port}"
        return urlunsplit((parts.scheme, netloc, parts.path, "", ""))
    except Exception:  # noqa: BLE001
        return "<redacted>"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    import logging as _logging

    configure_logging(getattr(_logging, settings.log_level.upper(), _logging.INFO))
    db = Database(settings)
    app.state.db = db
    app.state.cipher = Cipher(settings)
    # Standalone workers set NEWHUMAN_WORKER_IN_PROCESS=false; the API process
    # then neither claims turns nor recovers stale ones (no double processing).
    worker: WorkerLoop | None = None
    if settings.worker_enabled and settings.worker_in_process:
        worker = WorkerLoop(
            settings,
            db.sessionmaker,
            await build_llm_factory(app, db),
            await build_channel_factory(settings, db.sessionmaker, app.state.cipher),
        )
        await worker.start()
    app.state.worker = worker
    log.info(
        "startup",
        database=_redact_db_url(settings.database_url),
        worker_enabled=settings.worker_enabled,
        worker_in_process=settings.worker_in_process,
    )
    try:
        yield
    finally:
        if worker is not None:
            await worker.stop()
        await db.close()
        log.info("shutdown")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="NewHuman v2 API", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next: object) -> object:
        request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        request.state.request_id = request_id
        try:
            response = await call_next(request)  # type: ignore[operator]
        except Exception:
            log.exception("request_failed", request_id=request_id, path=request.url.path)
            raise
        response.headers["X-Request-ID"] = request_id  # type: ignore[attr-defined]
        # Only advertise a conformance level when one has been configured
        # (e.g. NEWHUMAN_PRS_LEVEL=L4 set after the black-box runner passes).
        if settings.prs_level:
            response.headers["X-PRS-Version"] = (  # type: ignore[attr-defined]
                f"prs=1.0;level={settings.prs_level}"
            )
        log.info(
            "access",
            request_id=request_id,
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,  # type: ignore[attr-defined]
        )
        return response

    app.include_router(v1_router)
    register_exception_handlers(app)

    # Optional same-origin web console: when NEWHUMAN_WEB_DIST points at the
    # built frontend bundle, serve it at "/" (API routes are already registered
    # above, so /api/v1/* still wins).  The SPA uses hash routing, so no
    # server-side catch-all is required.
    if settings.web_dist:
        from pathlib import Path as _Path

        from fastapi.staticfiles import StaticFiles

        dist = _Path(settings.web_dist)
        if dist.is_dir():
            app.mount("/", StaticFiles(directory=str(dist), html=True), name="web")

    return app
