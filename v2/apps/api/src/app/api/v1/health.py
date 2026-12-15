"""Health check routes (public)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(session: AsyncSession = Depends(get_session)) -> Any:
    try:
        await session.execute(text("SELECT 1"))
        db_status = "ok"
    except Exception:  # noqa: BLE001 - liveness must answer, not raise
        db_status = "error"
    # A database outage means this instance cannot serve: fail the probe.
    if db_status != "ok":
        return JSONResponse(status_code=503, content={"status": "error", "db": db_status})
    return {"status": "ok", "db": db_status}
