"""Provider routes (API keys never echoed)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Response, status

from app.api.deps import get_registry, require_auth
from app.domain.entities import ProviderCreate, ProviderPatch
from app.services.registry import RegistryService

router = APIRouter(prefix="/providers", tags=["providers"], dependencies=[Depends(require_auth)])


@router.get("")
async def list_providers(service: RegistryService = Depends(get_registry)) -> dict[str, Any]:
    items, total = await service.list_providers()
    return {"items": [item.model_dump(mode="json") for item in items], "total": total}


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_provider(
    payload: ProviderCreate, service: RegistryService = Depends(get_registry)
) -> dict[str, Any]:
    return (await service.create_provider(payload)).model_dump(mode="json")


@router.patch("/{provider_id}")
async def patch_provider(
    provider_id: str, payload: ProviderPatch, service: RegistryService = Depends(get_registry)
) -> dict[str, Any]:
    return (await service.patch_provider(provider_id, payload)).model_dump(mode="json")


@router.delete("/{provider_id}", response_class=Response)
async def delete_provider(
    provider_id: str, service: RegistryService = Depends(get_registry)
) -> Response:
    await service.delete_provider(provider_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
