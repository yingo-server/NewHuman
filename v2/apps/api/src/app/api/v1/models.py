"""Model registry routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Response, status

from app.api.deps import get_registry, require_auth
from app.domain.entities import ModelCreate, ModelPatch
from app.services.registry import RegistryService

router = APIRouter(prefix="/models", tags=["models"], dependencies=[Depends(require_auth)])


@router.get("")
async def list_models(service: RegistryService = Depends(get_registry)) -> dict[str, Any]:
    items, total = await service.list_models()
    return {"items": [item.model_dump(mode="json") for item in items], "total": total}


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_model(
    payload: ModelCreate, service: RegistryService = Depends(get_registry)
) -> dict[str, Any]:
    return (await service.create_model(payload)).model_dump(mode="json")


@router.patch("/{model_id}")
async def patch_model(
    model_id: str, payload: ModelPatch, service: RegistryService = Depends(get_registry)
) -> dict[str, Any]:
    return (await service.patch_model(model_id, payload)).model_dump(mode="json")


@router.delete("/{model_id}", response_class=Response)
async def delete_model(model_id: str, service: RegistryService = Depends(get_registry)) -> Response:
    await service.delete_model(model_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
