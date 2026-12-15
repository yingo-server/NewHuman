"""Resolve a ModelRef (settings value or registry id) to a concrete endpoint.

RFC-0001 I10 / P8: model references are global ids resolved through the
registry; an unregistered plain name falls back to (default provider, name).
"""

from __future__ import annotations

from app.core.errors import AppError
from app.core.security import Cipher
from app.domain.entities import SETTINGS_SCHEMA
from app.ports.repositories import (
    ModelRepository,
    ProviderRepository,
    SettingRepository,
)


class ModelResolutionService:
    def __init__(
        self,
        settings: SettingRepository,
        models: ModelRepository,
        providers: ProviderRepository,
        cipher: Cipher,
        default_provider: str = "default",
    ) -> None:
        self.settings_repo = settings
        self.models = models
        self.providers = providers
        self.cipher = cipher
        self.default_provider = default_provider

    async def main_model_ref(self) -> str:
        stored = await self.settings_repo.get_all()
        value = stored.get("main_model", SETTINGS_SCHEMA["main_model"].default)
        return str(value or "auto")

    async def resolve_ref(self, ref: str | None = None) -> tuple[str, str, str, str]:
        """Return (provider_id, upstream_model, base_url, api_key)."""
        ref = (ref or await self.main_model_ref()).strip() or "auto"
        provider_id = self.default_provider
        upstream = ref

        model = await self.models.get(ref)
        if model is not None:
            provider_id = model.provider_id
            upstream = model.name

        provider = await self.providers.get(provider_id)
        if provider is None and provider_id != self.default_provider:
            raise AppError(
                "provider_not_configured",
                f"Provider {provider_id} is not configured",
                503,
            )
        if provider is None:
            raise AppError(
                "provider_not_configured",
                "Default provider is not configured",
                503,
            )

        api_key = ""
        if provider.has_api_key:
            # Re-read the encrypted secret directly through the repository's
            # adapter is not exposed here; decrypt via a restricted helper.
            api_key = await self._decrypt_key(provider.id)
        return provider.id, upstream, provider.base_url, api_key

    async def _decrypt_key(self, provider_id: str) -> str:
        from sqlalchemy import select

        from app.adapters.db.models import ProviderModel
        from app.ports.repositories import ProviderRepository as _PR  # noqa: F401

        # ``ProviderView`` intentionally omits the secret; read only the
        # encrypted column here and decrypt with the injected cipher.
        session = getattr(self.providers, "session", None)
        if session is None:
            return ""
        row = await session.scalar(select(ProviderModel).where(ProviderModel.id == provider_id))
        if row is None or not row.api_key_enc:
            return ""
        try:
            return self.cipher.decrypt(row.api_key_enc)
        except Exception as exc:
            raise AppError("config_error", "Invalid FERNET_KEY", 500) from exc
