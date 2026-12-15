"""Domain error type and problem+json style exception handlers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.adapters.llm.openai import LLMAdapterError
from app.core.logging import get_logger

log = get_logger(__name__)


@dataclass
class AppError(Exception):
    """Expected application error safe to expose to clients."""

    code: str
    message: str
    status_code: int = 400
    extra: dict[str, Any] = field(default_factory=dict)

    def __str__(self) -> str:
        return self.message


def error_body(request: Request, code: str, message: str) -> dict[str, Any]:
    request_id = getattr(request.state, "request_id", "")
    return {
        "detail": message,
        "error": {"code": code, "message": message, "request_id": request_id},
    }


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        body = error_body(request, exc.code, exc.message)
        body["error"].update(exc.extra)
        return JSONResponse(status_code=exc.status_code, content=body)

    @app.exception_handler(LLMAdapterError)
    async def handle_llm_error(request: Request, exc: LLMAdapterError) -> JSONResponse:
        status = exc.status_hint if exc.status_hint in {502, 503} else 502
        # Never echo the raw upstream exception: it can contain the provider
        # base_url and response body. Detail goes to the server log only.
        log.exception("llm_adapter_error", error=str(exc))
        return JSONResponse(
            status_code=status,
            content=error_body(request, "llm_unavailable", "模型服务暂不可用，请稍后重试。"),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        message = str(exc.detail)
        return JSONResponse(
            status_code=exc.status_code,
            content=error_body(request, "http_error", message),
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=error_body(request, "validation_error", "Invalid request payload"),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled_error", error=str(exc))
        return JSONResponse(
            status_code=500,
            content=error_body(request, "internal_error", "Internal server error"),
        )
