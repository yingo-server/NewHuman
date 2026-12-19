"""Settings use cases with server-side schema validation.

Secrets (``spec.secret``) are encrypted at rest, masked on read, and an empty /
masked value on PATCH means "keep the stored secret".  Channel / QQ / OneBot
configuration therefore lives in the database and is editable from the WebUI —
no ``.env`` switching between test and production.
"""

from __future__ import annotations

from typing import Any

from app.core.errors import AppError
from app.domain.entities import SETTINGS_SCHEMA, settings_schema_items
from app.ports.repositories import SettingRepository

SECRET_MASK = "••••••••"
_ENC_PREFIX = "enc:"


def encrypt_secret(cipher: Any, value: str) -> str:
    if cipher is None:
        return value
    return _ENC_PREFIX + cipher.encrypt(value)


def decrypt_secret(cipher: Any, value: str) -> str:
    if not value.startswith(_ENC_PREFIX):
        return value
    if cipher is None:
        return ""
    try:
        return str(cipher.decrypt(value[len(_ENC_PREFIX) :]))
    except Exception:  # noqa: BLE001 - unreadable secret behaves as unset
        return ""


async def load_runtime_settings(repo: Any, cipher: Any = None) -> dict[str, Any]:
    """Actual (decrypted) runtime settings: stored values over schema defaults."""
    stored = await repo.get_all()
    out: dict[str, Any] = {}
    for key, spec in SETTINGS_SCHEMA.items():
        value = stored.get(key, spec.default)
        if spec.secret and isinstance(value, str):
            value = decrypt_secret(cipher, value)
        out[key] = value
    return out


class SettingsService:
    def __init__(
        self,
        settings_repo: SettingRepository,
        commit: Any,
        audit: Any = None,
        cipher: Any = None,
    ) -> None:
        self.repo = settings_repo
        self._commit = commit
        self._audit = audit
        self._cipher = cipher

    @staticmethod
    def schema() -> list[dict[str, object]]:
        """Serializable description of the server-side settings schema."""
        return [item.model_dump(mode="json") for item in settings_schema_items()]

    async def get_all(self) -> dict[str, object]:
        stored = await self.repo.get_all()
        result: dict[str, object] = {}
        for key, spec in SETTINGS_SCHEMA.items():
            value = stored.get(key, spec.default)
            if spec.secret:
                result[key] = SECRET_MASK if value else ""
            else:
                result[key] = value
        return result

    @staticmethod
    def validate(key: str, value: object) -> object:
        spec = SETTINGS_SCHEMA[key]
        if spec.type == "boolean":
            if not isinstance(value, bool):
                raise AppError("validation_error", f"{key} must be a boolean", 422)
            return value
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
            spec = SETTINGS_SCHEMA[key]
            # Blank / masked secret means "unchanged" (the UI never sees the value).
            if spec.secret and isinstance(value, str) and value in ("", SECRET_MASK):
                continue
            checked = self.validate(key, value)
            if spec.secret and isinstance(checked, str):
                checked = encrypt_secret(self._cipher, checked)
            valid[key] = checked
        try:
            if valid:
                await self.repo.upsert_many(valid)
                if self._audit is not None:
                    for key in valid:
                        # Only the key name is audited — values may be secrets.
                        await self._audit.record("admin", "settings.update", key)
            await self._commit()
        except AppError:
            raise
        except Exception as exc:
            raise AppError("internal_error", "Could not update settings", 500) from exc
        result = await self.get_all()
        return result, ignored
