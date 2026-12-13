"""Model and provider use cases (transaction boundary lives here)."""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Protocol

from app.core.errors import AppError
from app.core.security import Cipher, new_id
from app.domain.entities import (
    ModelCreate,
    ModelPatch,
    ModelView,
    ProviderCreate,
    ProviderKind,
    ProviderPatch,
    ProviderView,
)
from app.ports.repositories import (
    AuditRepository,
    ModelRepository,
    ProviderRepository,
)


class UnitOfWork(Protocol):
    async def commit(self) -> None: ...
    async def rollback(self) -> None: ...


def slugify(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", normalized.lower()).strip("-")
    return slug or "item"


class RegistryService:
    def __init__(
        self,
        models: ModelRepository,
        providers: ProviderRepository,
        audit: AuditRepository,
        cipher: Cipher,
        uow: UnitOfWork,
    ) -> None:
        self.models = models
        self.providers = providers
        self.audit = audit
        self.cipher = cipher
        self.uow = uow

    async def list_models(self) -> tuple[list[ModelView], int]:
        return await self.models.list_all()

    async def _unique_model_id(self, name: str) -> str:
        base = slugify(name)
        candidate = base
        suffix = 2
        while await self.models.get(candidate) is not None:
            candidate = f"{base}-{suffix}"
            suffix += 1
        return candidate

    async def create_model(self, payload: ModelCreate) -> ModelView:
        if await self.providers.get(payload.provider_id) is None:
            raise AppError("provider_not_found", "Provider does not exist", 404)
        existing = await self.models.find(payload.provider_id, payload.name)
        if existing is not None:
            # Idempotent create: same (provider_id, name) reuses the original id.
            return existing
        model_id = payload.id or await self._unique_model_id(payload.name)
        if await self.models.get(model_id) is not None:
            raise AppError("conflict", "Model id already exists", 409)
        model = ModelView(
            id=model_id,
            name=payload.name,
            provider_id=payload.provider_id,
            label=payload.label,
            context_window=payload.context_window,
        )
        try:
            created = await self.models.create(model)
            await self.audit.record("admin", "model.create", created.id)
            await self.uow.commit()
        except AppError:
            await self.uow.rollback()
            raise
        except Exception as exc:
            await self.uow.rollback()
            raise AppError("internal_error", "Could not create model", 500) from exc
        return created

    async def patch_model(self, model_id: str, payload: ModelPatch) -> ModelView:
        patch = payload.model_dump(exclude_unset=True, exclude_none=True)
        if not patch:
            raise AppError("validation_error", "No fields to update", 422)
        if "provider_id" in patch and await self.providers.get(patch["provider_id"]) is None:
            raise AppError("provider_not_found", "Provider does not exist", 404)
        try:
            updated = await self.models.update(model_id, patch)
            await self.audit.record("admin", "model.update", model_id)
            await self.uow.commit()
        except AppError:
            await self.uow.rollback()
            raise
        except Exception as exc:
            await self.uow.rollback()
            raise AppError("internal_error", "Could not update model", 500) from exc
        return updated

    async def delete_model(self, model_id: str) -> None:
        try:
            await self.models.delete(model_id)
            await self.audit.record("admin", "model.delete", model_id)
            await self.uow.commit()
        except AppError:
            await self.uow.rollback()
            raise
        except Exception as exc:
            await self.uow.rollback()
            raise AppError("internal_error", "Could not delete model", 500) from exc

    async def list_providers(self) -> tuple[list[ProviderView], int]:
        return await self.providers.list_all()

    async def create_provider(self, payload: ProviderCreate) -> ProviderView:
        provider_id = payload.id or new_id()
        if await self.providers.get(provider_id) is not None:
            raise AppError("conflict", "Provider id already exists", 409)
        encrypted = ""
        if payload.api_key:
            try:
                encrypted = self.cipher.encrypt(payload.api_key)
            except Exception as exc:
                raise AppError("config_error", "Invalid FERNET_KEY", 500) from exc
        provider = ProviderView(
            id=provider_id,
            name=payload.name,
            base_url=payload.base_url,
            kind=payload.kind,
        )
        try:
            created = await self.providers.create(provider, encrypted)
            await self.audit.record("admin", "provider.create", created.id)
            await self.uow.commit()
        except AppError:
            await self.uow.rollback()
            raise
        except Exception as exc:
            await self.uow.rollback()
            raise AppError("internal_error", "Could not create provider", 500) from exc
        return created

    async def patch_provider(self, provider_id: str, payload: ProviderPatch) -> ProviderView:
        patch: dict[str, Any] = payload.model_dump(
            exclude_unset=True, exclude_none=True, exclude={"api_key"}
        )
        if "kind" in patch and isinstance(patch["kind"], ProviderKind):
            patch["kind"] = patch["kind"].value
        encrypted: str | None = None
        key_provided = "api_key" in payload.model_fields_set
        if key_provided and payload.api_key:
            try:
                encrypted = self.cipher.encrypt(payload.api_key)
            except Exception as exc:
                raise AppError("config_error", "Invalid FERNET_KEY", 500) from exc
        if not patch and not key_provided:
            raise AppError("validation_error", "No fields to update", 422)
        try:
            updated = await self.providers.update(provider_id, patch, encrypted)
            await self.audit.record("admin", "provider.update", provider_id)
            await self.uow.commit()
        except AppError:
            await self.uow.rollback()
            raise
        except Exception as exc:
            await self.uow.rollback()
            raise AppError("internal_error", "Could not update provider", 500) from exc
        return updated

    async def delete_provider(self, provider_id: str) -> None:
        try:
            await self.providers.delete(provider_id)
            await self.audit.record("admin", "provider.delete", provider_id)
            await self.uow.commit()
        except AppError:
            await self.uow.rollback()
            raise
        except Exception as exc:
            await self.uow.rollback()
            raise AppError("internal_error", "Could not delete provider", 500) from exc
