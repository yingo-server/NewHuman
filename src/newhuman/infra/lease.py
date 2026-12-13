# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""Cross-process session lease.

A turn may run in the web process (rehearsal) or the QQ process (real reply).
Only one of them may own a session at a time, otherwise two generations write
the same dialogue and both consume the same passive msg_id.
"""
from __future__ import annotations

import os
import time
import uuid
from pathlib import Path

from newhuman.infra.db import tx


def acquire(root: str | Path, bot_id: str, session_id: str, ttl: int = 180) -> str | None:
    now = int(time.time())
    owner = f"{os.getpid()}:{uuid.uuid4().hex[:8]}"
    with tx(root) as c:
        row = c.execute(
            "SELECT owner, expires_at FROM session_leases WHERE bot_id=? AND session_id=?",
            (bot_id, session_id),
        ).fetchone()
        if row and int(row["expires_at"]) > now:
            return None
        c.execute(
            """INSERT INTO session_leases(bot_id,session_id,owner,expires_at)
               VALUES (?,?,?,?)
               ON CONFLICT(bot_id,session_id) DO UPDATE SET
                 owner=excluded.owner, expires_at=excluded.expires_at""",
            (bot_id, session_id, owner, now + ttl),
        )
        return owner


def renew(root: str | Path, bot_id: str, session_id: str, owner: str, ttl: int = 180) -> bool:
    """Extend the lease if we still own it. Returns False if ownership was lost."""
    now = int(time.time())
    with tx(root) as c:
        cur = c.execute(
            "UPDATE session_leases SET expires_at=? "
            "WHERE bot_id=? AND session_id=? AND owner=?",
            (now + ttl, bot_id, session_id, owner),
        )
        return cur.rowcount > 0


def owns(root: str | Path, bot_id: str, session_id: str, owner: str) -> bool:
    """True iff the caller still holds the lease (fencing check before sending)."""
    now = int(time.time())
    with tx(root) as c:
        row = c.execute(
            "SELECT owner, expires_at FROM session_leases WHERE bot_id=? AND session_id=?",
            (bot_id, session_id),
        ).fetchone()
        return bool(row and row["owner"] == owner and int(row["expires_at"]) > now)


def release(root: str | Path, bot_id: str, session_id: str, owner: str) -> None:
    try:
        with tx(root) as c:
            c.execute(
                "DELETE FROM session_leases WHERE bot_id=? AND session_id=? AND owner=?",
                (bot_id, session_id, owner),
            )
    except Exception:
        return
