"""Settings use cases with server-side schema validation."""

from __future__ import annotations

from typing import Any

from app.core.errors import AppError
from app.domain.entities import SETTINGS_SCHEMA, settings_schema_items
from app.ports.repositories import SettingRepository


class SettingsService:
    def __init__(self, settings_repo: SettingRepository, commit: Any, audit: Any = None) -> None:
        self.repo = settings_repo
        self._commit = commit
        self._audit = audit

    @staticmethod
    def schema() -> list[dict[str, object]]:
        """Serializable description of the server-side settings schema."""
        return [item.model_dump(mode="json") for item in settings_schema_items()]

    async def get_all(self) -> dict[str, object]:
        stored = await self.repo.get_all()
        result: dict[str, object] = {}
        for key, spec in SETTINGS_SCHEMA.items():
            result[key] = stored.get(key, spec.default)
        return result

    @staticmethod
    def validate(key: str, value: object) -> object:
        spec = SETTINGS_SCHEMA[key]
        if spec.type == "number":
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise AppError("validation_error", f"{key} must be a number", 422)
            number = float(value)
            if spec.ge is not None and number < spec.ge:
                raise AppError("validation_error", f"{key} is below minimum", 422)
            if spec.le is not None and number > spec.le:
                raise AppError("validation_error", f"{key} is above maximum", 422)
            return value
        if spec.type == "string":
            if not isinstance(value, str):
                raise AppError("validation_error", f"{key} must be a string", 422)
            if spec.enum is not None and value not in spec.enum:
                raise AppError(
                    "validation_error",
                    f"{key} must be one of {', '.join(str(e) for e in spec.enum)}",
                    422,
                )
            return value
        raise AppError("config_error", f"Unsupported setting type for {key}", 500)

    async def patch(self, values: dict[str, object]) -> tuple[dict[str, object], list[str]]:
        valid: dict[str, object] = {}
        ignored: list[str] = []
        for key, value in values.items():
            if key not in SETTINGS_SCHEMA:
                ignored.append(key)
                continue
            valid[key] = self.validate(key, value)
        try:
            await self.repo.upsert_many(valid)
            if self._audit is not None:
                for key in valid:
                    await self._audit.record("admin", "settings.update", key)
            await self._commit()
        except AppError:
            raise
        except Exception as exc:
            raise AppError("internal_error", "Could not update settings", 500) from exc
        result = await self.get_all()
        return result, ignored
