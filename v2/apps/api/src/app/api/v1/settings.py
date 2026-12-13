"""Settings routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.api.deps import get_settings_service, require_auth
from app.services.settings import SettingsService

router = APIRouter(prefix="/settings", tags=["settings"], dependencies=[Depends(require_auth)])


@router.get("/schema")
async def get_settings_schema(
    service: SettingsService = Depends(get_settings_service),
) -> dict[str, Any]:
    return {"items": service.schema()}


@router.get("")
async def get_settings(service: SettingsService = Depends(get_settings_service)) -> dict[str, Any]:
    return await service.get_all()


@router.patch("")
async def patch_settings(
    payload: dict[str, Any], service: SettingsService = Depends(get_settings_service)
) -> dict[str, Any]:
    values, ignored = await service.patch(payload)
    return {"settings": values, "ignored": ignored}
