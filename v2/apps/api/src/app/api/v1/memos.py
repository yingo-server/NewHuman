"""Memo admin routes. Business logic lives in MemoService."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.api.deps import get_memo_service, require_auth
from app.services.memos import MemoService

router = APIRouter(prefix="/memos", tags=["memos"], dependencies=[Depends(require_auth)])


class ApproveRequest(BaseModel):
    suggestion: str | None = None


@router.get("")
async def list_memos(
    status: Literal["pending", "approved", "rejected", "all"] = Query(default="all"),
    service: MemoService = Depends(get_memo_service),
) -> dict[str, Any]:
    return await service.list(status)


@router.post("/{memo_id}/approve")
async def approve_memo(
    memo_id: str,
    payload: ApproveRequest = ApproveRequest(),
    service: MemoService = Depends(get_memo_service),
) -> dict[str, Any]:
    memo = await service.approve(memo_id, payload.suggestion)
    return {"ok": True, "memo": memo}


@router.post("/{memo_id}/reject")
async def reject_memo(
    memo_id: str, service: MemoService = Depends(get_memo_service)
) -> dict[str, Any]:
    memo = await service.reject(memo_id)
    return {"ok": True, "memo": memo}


@router.post("/{memo_id}/read")
async def read_memo(
    memo_id: str, service: MemoService = Depends(get_memo_service)
) -> dict[str, Any]:
    memo = await service.read(memo_id)
    return {"ok": True, "memo": memo}
