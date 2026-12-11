# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""Versioned backend API. The legacy /api surface stays for the old UI."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from newhuman.core.service import Backend
from newhuman.infra.trace import current as trace_id
from newhuman.web.state import settings

router = APIRouter(prefix="/api/v2", tags=["v2"])

def backend() -> Backend:
    return Backend(settings)

@router.get("/health")
def health():
    return {"ok": True, "trace_id": trace_id(), **backend().diagnostics()}

@router.get("/sessions")
def sessions(bot_id: str = ""):
    return {"sessions": backend().store.sessions(bot_id)}

@router.post("/sessions")
async def ensure_session(request: Request):
    body = await request.json()
    bot_id = str(body.get("bot_id") or "default")
    sid = str(body.get("session_id") or "").strip()
    if not sid:
        raise HTTPException(400, "session_id is required")
    return backend().ensure_session(
        bot_id, sid, kind=str(body.get("kind") or "group"),
        protocol=str(body.get("protocol") or ""), note=str(body.get("note") or ""),
    )

@router.get("/sessions/{bot_id}/{session_id}/messages")
def messages(bot_id: str, session_id: str, limit: int = 100):
    return {"messages": backend().history(bot_id, session_id, limit)}

@router.post("/sessions/{bot_id}/{session_id}/messages")
async def append_message(bot_id: str, session_id: str, request: Request):
    body = await request.json()
    body.setdefault("dir", "in")
    rec, duplicate = backend().send(bot_id, session_id, body)
    return {"ok": True, "duplicate": duplicate, "message": rec}

@router.get("/sessions/{bot_id}/{session_id}/persona")
def persona(bot_id: str, session_id: str):
    return {"persona": backend().persona(bot_id, session_id)}

@router.put("/sessions/{bot_id}/{session_id}/persona")
async def set_persona(bot_id: str, session_id: str, request: Request):
    body = await request.json()
    text = str(body.get("text") or "").strip()
    if not text:
        raise HTTPException(400, "persona text is required")
    return {"ok": True, "persona": backend().set_persona(bot_id, session_id, text)}

@router.get("/memos")
def memos(bot_id: str = "", session_id: str = ""):
    return {"memos": backend().memos(bot_id, session_id)}

@router.get("/audit")
def audit(limit: int = 100):
    return {"audit": backend().audit(limit)}

@router.get("/jobs/claim")
def claim_job(lease: int = 60):
    return {"job": backend().store.claim_job(lease)}

@router.post("/jobs/{job_id}/complete")
async def complete_job(job_id: str, request: Request):
    body = await request.json()
    backend().store.complete_job(job_id, bool(body.get("ok", True)), str(body.get("error") or ""))
    return {"ok": True}
