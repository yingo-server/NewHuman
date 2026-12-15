"""Authentication routes."""

from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.api.deps import get_auth_service, require_auth
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])

# Simple in-process brute-force guard: 10 failures per IP within 5 minutes.
_FAIL_LIMIT = 10
_FAIL_WINDOW = 300.0
_failures: dict[str, tuple[int, float]] = {}


def _check_lockout(ip: str) -> None:
    now = time.time()
    count, start = _failures.get(ip, (0, now))
    if now - start > _FAIL_WINDOW:
        _failures.pop(ip, None)
        return
    if count >= _FAIL_LIMIT:
        raise HTTPException(429, "尝试次数过多，请 5 分钟后再试。")


class LoginRequest(BaseModel):
    password: str = Field(min_length=1)


class LoginResponse(BaseModel):
    token: str
    expires_at: str


@router.post("/login")
async def login(
    payload: LoginRequest, request: Request, service: AuthService = Depends(get_auth_service)
) -> LoginResponse:
    ip = request.client.host if request.client else "unknown"
    _check_lockout(ip)
    try:
        token, expires_at = await service.login(payload.password)
    except Exception:
        now = time.time()
        count, start = _failures.get(ip, (0, now))
        if now - start > _FAIL_WINDOW:
            count, start = 0, now
        _failures[ip] = (count + 1, start)
        raise
    _failures.pop(ip, None)
    return LoginResponse(token=token, expires_at=expires_at.isoformat())


@router.post("/logout")
async def logout(
    token: str = Depends(require_auth),
    service: AuthService = Depends(get_auth_service),
) -> dict[str, Any]:
    await service.logout(token)
    return {"ok": True}
