"""Authentication routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import get_auth_service, require_auth
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    password: str = Field(min_length=1)


class LoginResponse(BaseModel):
    token: str
    expires_at: str


@router.post("/login")
async def login(
    payload: LoginRequest, service: AuthService = Depends(get_auth_service)
) -> LoginResponse:
    token, expires_at = await service.login(payload.password)
    return LoginResponse(token=token, expires_at=expires_at.isoformat())


@router.post("/logout")
async def logout(
    token: str = Depends(require_auth),
    service: AuthService = Depends(get_auth_service),
) -> dict[str, Any]:
    await service.logout(token)
    return {"ok": True}
