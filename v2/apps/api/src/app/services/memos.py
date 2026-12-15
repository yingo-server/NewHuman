"""MemoService — approval gate for persona evolution (RFC-0001 I11 / P7)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Protocol

from app.core.errors import AppError
from app.core.security import new_id


class UnitOfWork(Protocol):
    async def commit(self) -> None: ...
    async def rollback(self) -> None: ...


class MemoService:
    def __init__(self, memos: Any, dialogue: Any, uow: UnitOfWork, audit: Any = None) -> None:
        self.memos = memos
        self.dialogue = dialogue
        self.uow = uow
        self.audit = audit

    async def _audit(self, action: str, memo_id: str) -> None:
        if self.audit is not None:
            await self.audit.record("admin", action, memo_id)

    async def create(self, data: dict[str, Any]) -> dict[str, Any]:
        try:
            memo = await self.memos.create(data)
            await self.uow.commit()
        except Exception as exc:
            await self.uow.rollback()
            raise AppError("internal_error", "Could not create memo", 500) from exc
        return memo

    async def list(self, status: str = "all") -> dict[str, Any]:
        if status not in {"pending", "approved", "rejected", "all"}:
            raise AppError("validation_error", "Invalid memo status", 422)
        items = await self.memos.list(status)
        return {"items": items, "total": len(items)}

    async def approve(self, memo_id: str, suggestion: str | None = None) -> dict[str, Any]:
        """Approve a pending memo and append one governed dialogue entry."""
        try:
            memo = await self.memos.get(memo_id)
            if memo is None:
                raise AppError("not_found", "Memo not found", 404)
            if memo["status"] != "pending":
                raise AppError("conflict", "Memo already resolved", 409)
            text = suggestion if suggestion is not None else memo["suggestion"]
            resolved = await self.memos.resolve(memo_id, "approved", text)
            if resolved is None:
                raise AppError("conflict", "Memo already resolved", 409)
            # Approval is the only legal path for a memo to affect persona.
            await self._audit("memo.approve", memo_id)
            await self.dialogue.append(
                {
                    "id": new_id(),
                    "session_id": memo["session_id"],
                    "role": "system",
                    "text": text,
                    "memo_id": memo_id,
                    "published": False,
                    "drill": False,
                    "created_at": datetime.now(UTC),
                }
            )
            await self.uow.commit()
        except AppError:
            await self.uow.rollback()
            raise
        except Exception as exc:
            await self.uow.rollback()
            raise AppError("internal_error", "Could not approve memo", 500) from exc
        return resolved

    async def reject(self, memo_id: str) -> dict[str, Any]:
        try:
            memo = await self.memos.get(memo_id)
            if memo is None:
                raise AppError("not_found", "Memo not found", 404)
            if memo["status"] != "pending":
                raise AppError("conflict", "Memo already resolved", 409)
            resolved = await self.memos.resolve(memo_id, "rejected")
            if resolved is None:
                raise AppError("conflict", "Memo already resolved", 409)
            await self._audit("memo.reject", memo_id)
            # Reject MUST NOT append to the operator dialogue.
            await self.uow.commit()
        except AppError:
            await self.uow.rollback()
            raise
        except Exception as exc:
            await self.uow.rollback()
            raise AppError("internal_error", "Could not reject memo", 500) from exc
        return resolved

    async def read(self, memo_id: str) -> dict[str, Any]:
        try:
            memo = await self.memos.mark_read(memo_id)
            if memo is None:
                raise AppError("not_found", "Memo not found", 404)
            await self._audit("memo.read", memo_id)
            await self.uow.commit()
        except AppError:
            await self.uow.rollback()
            raise
        except Exception as exc:
            await self.uow.rollback()
            raise AppError("internal_error", "Could not read memo", 500) from exc
        return memo
