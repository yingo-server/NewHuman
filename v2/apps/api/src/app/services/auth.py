"""Authentication use cases (login, validation, logout)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from functools import lru_cache

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import (
    generate_token,
    hash_password,
    token_expiry,
    token_hash,
    verify_password,
)
from app.ports.repositories import TokenRepository


@lru_cache(maxsize=8)
def _admin_hash(secret: str) -> str:
    """Hash the configured admin secret once (argon2), never compare plaintext."""
    return hash_password(secret)


class AuthService:
    def __init__(
        self,
        settings: Settings,
        tokens: TokenRepository,
        commit: Callable[[], Awaitable[None]],
        rollback: Callable[[], Awaitable[None]],
    ) -> None:
        self.settings = settings
        self.tokens = tokens
        self._commit = commit
        self._rollback = rollback

    async def login(self, password: str) -> tuple[str, datetime]:
        if not verify_password(password, _admin_hash(self.settings.admin_password)):
            raise AppError("invalid_credentials", "Invalid password", 401)
        token = generate_token()
        expires_at = token_expiry(self.settings.token_ttl)
        try:
            await self.tokens.create(token_hash(token), expires_at)
            await self._commit()
        except Exception as exc:
            await self._rollback()
            raise AppError("internal_error", "Could not issue token", 500) from exc
        return token, expires_at

    async def validate(self, token: str) -> bool:
        valid = await self.tokens.exists_valid(token_hash(token), datetime.now(UTC))
        if not valid:
            raise AppError("unauthorized", "Invalid or expired token", 401)
        return True

    async def logout(self, token: str) -> None:
        try:
            await self.tokens.delete(token_hash(token))
            await self._commit()
        except Exception as exc:
            await self._rollback()
            raise AppError("internal_error", "Could not revoke token", 500) from exc
