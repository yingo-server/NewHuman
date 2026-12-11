# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""SQLite backend store for the v2 service layer.

This is the authoritative write path for sessions, messages, turns, personas,
memories (memos), jobs, media metadata and audit. Legacy JSON remains readable
by the old runtime during migration, but new backend APIs use this store.
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any

from newhuman.infra.db import tx


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


class BackendStore:
    def __init__(self, root: str | Path):
        self.root = Path(root)

    # ---------- sessions ----------
    def ensure_session(self, bot_id: str, session_id: str, kind: str = "group",
                       protocol: str = "", note: str = "") -> dict:
        now = int(time.time())
        with tx(self.root) as c:
            c.execute(
                """INSERT INTO sessions(bot_id,session_id,kind,protocol,note,created_at,last_active_at)
                   VALUES (?,?,?,?,?,?,?)
                   ON CONFLICT(bot_id,session_id) DO UPDATE SET last_active_at=excluded.last_active_at""",
                (bot_id, session_id, kind, protocol, note, now, now),
            )
            row = c.execute("SELECT * FROM sessions WHERE bot_id=? AND session_id=?", (bot_id, session_id)).fetchone()
            return dict(row)

    def sessions(self, bot_id: str = "") -> list[dict]:
        with tx(self.root) as c:
            if bot_id:
                rows = c.execute("SELECT * FROM sessions WHERE bot_id=? ORDER BY last_active_at DESC", (bot_id,))
            else:
                rows = c.execute("SELECT * FROM sessions ORDER BY last_active_at DESC")
            return [dict(r) for r in rows]

    # ---------- messages ----------
    def append_message(self, bot_id: str, session_id: str, rec: dict) -> tuple[dict, bool]:
        """Insert once per platform_id. Returns (record, duplicate)."""
        mid = str(rec.get("id") or _id("msg"))
        platform = str(rec.get("platform_id") or "")
        with tx(self.root) as c:
            if platform:
                row = c.execute(
                    "SELECT * FROM messages WHERE bot_id=? AND session_id=? AND platform_id=?",
                    (bot_id, session_id, platform),
                ).fetchone()
                if row:
                    return dict(row), True
            cur = c.execute(
                """INSERT OR IGNORE INTO messages
                   (id,bot_id,session_id,ts,dir,status,sender_id,sender_name,text,media_json,turn_id,kind,platform_id)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (mid, bot_id, session_id, int(rec.get("ts") or time.time()),
                 str(rec.get("dir") or "in"), str(rec.get("status") or ""),
                 str(rec.get("sender_id") or ""), str(rec.get("sender_name") or ""),
                 str(rec.get("text") or rec.get("raw_text") or ""),
                 json.dumps(rec.get("media") or [], ensure_ascii=False),
                 str(rec.get("turn_id") or ""), str(rec.get("kind") or "chat"), platform),
            )
            if cur.rowcount == 0:
                row = c.execute("SELECT * FROM messages WHERE id=?", (mid,)).fetchone()
                return (dict(row) if row else {**rec, "id": mid}), True
        return {**rec, "id": mid}, False

    def messages(self, bot_id: str, session_id: str, limit: int = 100) -> list[dict]:
        limit = max(1, min(int(limit), 500))
        with tx(self.root) as c:
            rows = c.execute(
                """SELECT * FROM messages WHERE bot_id=? AND session_id=?
                   ORDER BY ts DESC LIMIT ?""",
                (bot_id, session_id, limit),
            ).fetchall()
            return [dict(r) for r in reversed(rows)]

    # ---------- turns ----------
    def record_turn(self, turn: dict) -> None:
        tid = str(turn.get("id") or _id("turn"))
        steps = turn.get("steps") or []
        usage_in = sum(int((s.get("usage") or {}).get("input_tokens", 0) or 0) for s in steps)
        usage_out = sum(int((s.get("usage") or {}).get("output_tokens", 0) or 0) for s in steps)
        duration = sum(int(s.get("duration_ms", 0) or 0) for s in steps)
        model = next((s.get("model") for s in reversed(steps) if s.get("kind") == "llm" and s.get("model")), "")
        decision = next((s.get("decision") for s in steps if s.get("kind") == "post"), turn.get("decision", ""))
        with tx(self.root) as c:
            c.execute(
                """INSERT INTO turns(turn_id,trace_id,bot_id,session_id,ts,source,mode,decision,category,
                                     model,input_tokens,output_tokens,duration_ms,fast)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(turn_id) DO UPDATE SET
                     decision=CASE WHEN excluded.decision<>'' THEN excluded.decision ELSE turns.decision END,
                     category=CASE WHEN excluded.category<>'' THEN excluded.category ELSE turns.category END""",
                (tid, str(turn.get("trace_id") or ""),
                 str(turn.get("bot_id") or ""), str(turn.get("session_id") or ""),
                 int(turn.get("ts") or time.time()), str(turn.get("source") or ""),
                 str(turn.get("mode") or ""), str(decision or ""), str(turn.get("category") or ""),
                 str(model or ""), usage_in, usage_out, duration, 1 if turn.get("fast") else 0),
            )
            for i, step in enumerate(steps):
                c.execute(
                    "INSERT OR REPLACE INTO turn_steps(turn_id,seq,kind,payload_json) VALUES (?,?,?,?)",
                    (tid, i, str(step.get("kind") or ""), json.dumps(step, ensure_ascii=False)),
                )

    # ---------- memos ----------
    def add_memo(self, bot_id: str, session_id: str, **kw: Any) -> dict:
        mid = str(kw.get("id") or _id("memo"))
        with tx(self.root) as c:
            c.execute(
                """INSERT INTO memos(id,bot_id,session_id,status,severity,category,reason,suggested,turn_id,created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (mid, bot_id, session_id, str(kw.get("status") or "pending"),
                 str(kw.get("severity") or ""), str(kw.get("category") or ""),
                 str(kw.get("reason") or ""), str(kw.get("suggested") or ""),
                 str(kw.get("turn_id") or ""), int(kw.get("created_at") or time.time())),
            )
        return {"id": mid, **kw}

    def memos(self, bot_id: str = "", session_id: str = "", status: str = "pending") -> list[dict]:
        with tx(self.root) as c:
            q = "SELECT * FROM memos WHERE 1=1"
            args: list[Any] = []
            if bot_id:
                q += " AND bot_id=?"; args.append(bot_id)
            if session_id:
                q += " AND session_id=?"; args.append(session_id)
            if status:
                q += " AND status=?"; args.append(status)
            q += " ORDER BY created_at DESC"
            return [dict(r) for r in c.execute(q, args)]

    def resolve_memo(self, memo_id: str, status: str = "resolved") -> bool:
        with tx(self.root) as c:
            cur = c.execute("UPDATE memos SET status=?, resolved_at=? WHERE id=?", (status, int(time.time()), memo_id))
            return cur.rowcount > 0

    # ---------- personas / prompts ----------
    def persona(self, bot_id: str, session_id: str) -> dict | None:
        with tx(self.root) as c:
            row = c.execute(
                "SELECT * FROM personas WHERE bot_id=? AND session_id=? ORDER BY version DESC LIMIT 1",
                (bot_id, session_id),
            ).fetchone()
            return dict(row) if row else None

    def set_persona(self, bot_id: str, session_id: str, text: str) -> dict:
        with tx(self.root) as c:
            row = c.execute("SELECT MAX(version) v FROM personas WHERE bot_id=? AND session_id=?", (bot_id, session_id)).fetchone()
            version = int(row["v"] or 0) + 1
            c.execute(
                "INSERT INTO personas(bot_id,session_id,version,text,created_at) VALUES (?,?,?,?,?)",
                (bot_id, session_id, version, text, int(time.time())),
            )
            return {"version": version, "text": text}

    def persona_versions(self, bot_id: str, session_id: str) -> list[dict]:
        with tx(self.root) as c:
            rows = c.execute(
                "SELECT version,created_at FROM personas WHERE bot_id=? AND session_id=? ORDER BY version DESC",
                (bot_id, session_id),
            )
            return [dict(r) for r in rows]

    def prompt_get(self, bot_id: str, name: str) -> dict | None:
        with tx(self.root) as c:
            row = c.execute("SELECT * FROM prompts WHERE bot_id=? AND name=?", (bot_id, name)).fetchone()
            return dict(row) if row else None

    def prompt_set(self, bot_id: str, name: str, text: str) -> dict:
        now = int(time.time())
        with tx(self.root) as c:
            row = c.execute("SELECT version FROM prompts WHERE bot_id=? AND name=?", (bot_id, name)).fetchone()
            version = int(row["version"] if row else 0) + 1
            c.execute(
                """INSERT INTO prompts(bot_id,name,text,version,updated_at) VALUES (?,?,?,?,?)
                   ON CONFLICT(bot_id,name) DO UPDATE SET text=excluded.text,version=excluded.version,updated_at=excluded.updated_at""",
                (bot_id, name, text, version, now),
            )
            return {"bot_id": bot_id, "name": name, "text": text, "version": version}

    # ---------- jobs ----------
    def enqueue(self, kind: str, payload: dict, run_at: int = 0) -> str:
        jid = _id("job")
        now = int(time.time())
        with tx(self.root) as c:
            c.execute(
                """INSERT INTO jobs(id,kind,payload_json,state,run_at,created_at,updated_at)
                   VALUES (?,?,?,?,?,?,?)""",
                (jid, kind, json.dumps(payload, ensure_ascii=False), "queued", run_at or now, now, now),
            )
        return jid

    def claim_job(self, lease: int = 60) -> dict | None:
        now = int(time.time())
        with tx(self.root) as c:
            row = c.execute(
                """SELECT * FROM jobs WHERE state='queued' AND run_at<=?
                   ORDER BY run_at LIMIT 1""", (now,)
            ).fetchone()
            if not row:
                return None
            c.execute(
                "UPDATE jobs SET state='running',lease_until=?,attempts=attempts+1,updated_at=? WHERE id=?",
                (now + lease, now, row["id"]),
            )
            out = dict(row)
            out["payload"] = json.loads(out.pop("payload_json") or "{}")
            return out

    def complete_job(self, job_id: str, ok: bool = True, error: str = "") -> None:
        with tx(self.root) as c:
            c.execute(
                "UPDATE jobs SET state=?,updated_at=? WHERE id=?",
                ("done" if ok else "failed", int(time.time()), job_id),
            )

    # ---------- audit / media ----------
    def audit(self, actor: str, action: str, target: str, before: Any = None,
              after: Any = None, trace_id: str = "") -> None:
        with tx(self.root) as c:
            c.execute(
                "INSERT INTO audit(ts,actor,action,target,before_json,after_json,trace_id) VALUES (?,?,?,?,?,?,?)",
                (int(time.time()), actor, action, target,
                 json.dumps(before, ensure_ascii=False) if before is not None else "",
                 json.dumps(after, ensure_ascii=False) if after is not None else "", trace_id),
            )

    def audit_log(self, limit: int = 100) -> list[dict]:
        with tx(self.root) as c:
            rows = c.execute("SELECT * FROM audit ORDER BY id DESC LIMIT ?", (max(1, min(limit, 500)),))
            return [dict(r) for r in rows]

    def add_media(self, sha256: str, mime: str, size: int, path: str) -> None:
        with tx(self.root) as c:
            c.execute(
                "INSERT OR REPLACE INTO media(sha256,mime,size,path,created_at) VALUES (?,?,?,?,?)",
                (sha256, mime, size, path, int(time.time())),
            )

    def media(self, limit: int = 100) -> list[dict]:
        with tx(self.root) as c:
            rows = c.execute("SELECT * FROM media ORDER BY created_at DESC LIMIT ?", (limit,))
            return [dict(r) for r in rows]
