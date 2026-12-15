"""Application composition root."""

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

log = get_logger("app")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    import logging as _logging

    configure_logging(getattr(_logging, settings.log_level.upper(), _logging.INFO))
    db = Database(settings)
    app.state.db = db
    app.state.cipher = Cipher(settings)
    log.info("startup", database=settings.database_url)
    yield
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
        response.headers["X-PRS-Version"] = "prs=1.0;level=L4"  # type: ignore[attr-defined]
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
    return app
