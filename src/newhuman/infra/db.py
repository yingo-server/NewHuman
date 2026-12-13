# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""SQLite telemetry store.

JSON remains the source of truth for conversation state. SQLite is the
queryable event/turn index so dashboards and audits do not scan 100k-record
JSON files. WAL + busy_timeout make it safe for web and QQ processes.
"""
from __future__ import annotations

import os
import sqlite3
import threading
import time
import logging
from contextlib import contextmanager
from pathlib import Path

_DB: dict[str, sqlite3.Connection] = {}
_LOCKS: dict[str, threading.RLock] = {}

def db_path(root: str | Path) -> Path:
    return Path(root) / "newhuman.db"

def connect(root: str | Path) -> sqlite3.Connection:
    path = db_path(root)
    key = str(path.resolve())
    conn = _DB.get(key)
    if conn is not None:
        return conn
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=5, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)")
    applied = {int(r["version"]) for r in conn.execute("SELECT version FROM schema_version").fetchall()}
    for migration in sorted((Path(__file__).with_name("migrations")).glob("*.sql")):
        try:
            version = int(migration.stem.split("_", 1)[0])
        except ValueError:
            continue
        # Apply by *set membership*, not max(version): an out-of-order version
        # (e.g. a later 010 already recorded) must not skip an earlier 004 that
        # was never actually applied.
        if version in applied:
            continue
        conn.executescript(migration.read_text(encoding="utf-8"))
        conn.execute("INSERT INTO schema_version(version) VALUES (?)", (version,))
        conn.commit()
        applied.add(version)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    _DB[key] = conn
    _LOCKS[key] = threading.RLock()
    return conn

def _lock(root: str | Path) -> threading.RLock:
    connect(root)
    return _LOCKS[str(db_path(root).resolve())]

@contextmanager
def tx(root: str | Path):
    """Exclusive write transaction. Use for multi-table state changes."""
    with _lock(root):
        conn = connect(root)
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise

def claim(root: str | Path, scope: str, key: str) -> bool:
    """Atomically claim an external event; False means already processed.

    On a storage error we return False (treat as duplicate) rather than True:
    dropping one message is far better than double-sending to a group.
    """
    try:
        with _lock(root):
            conn = connect(root)
            cur = conn.execute(
                "INSERT OR IGNORE INTO idempotency(scope,key,created_at) VALUES (?,?,?)",
                (scope, key, int(time.time())),
            )
            conn.commit()
            return cur.rowcount == 1
    except Exception as exc:  # noqa: BLE001
        logging.getLogger("newhuman.infra.db").warning(
            "idempotency claim failed, treating as duplicate: %s", exc)
        return False

def record_turn(root: str | Path, bot_id: str, session_id: str, turn: dict) -> None:
    try:
        with _lock(root):
            conn = connect(root)
            steps = turn.get("steps") or []
            usage = {"input_tokens": 0, "output_tokens": 0}
            model = ""
            duration = 0
            fast = 0
            decision = ""
            category = ""
            mode = turn.get("mode", "")
            for step in steps:
                kind = step.get("kind")
                u = step.get("usage") or {}
                usage["input_tokens"] += int(u.get("input_tokens", 0) or 0)
                usage["output_tokens"] += int(u.get("output_tokens", 0) or 0)
                duration += int(step.get("duration_ms", 0) or 0)
                if kind == "llm":
                    model = str(step.get("model") or model)
                if kind == "post":
                    decision = str(step.get("decision") or decision)
                    category = str(step.get("category") or category)
                if kind == "publish" and step.get("fast"):
                    fast = 1
            decision = str(turn.get("decision") or decision)
            conn.execute(
                """INSERT OR IGNORE INTO turns
                   (turn_id,bot_id,session_id,ts,source,mode,decision,category,model,
                    input_tokens,output_tokens,duration_ms,fast)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (str(turn.get("id") or f"trace_{time.time_ns()}"), bot_id, session_id,
                 int(turn.get("ts") or time.time()), str(turn.get("source") or ""),
                 mode, decision, category, model, usage["input_tokens"],
                 usage["output_tokens"], duration, fast),
            )
            conn.commit()
    except Exception:
        return

def record_event(root: str | Path, bot_id: str, session_id: str, evt: dict) -> None:
    try:
        with _lock(root):
            conn = connect(root)
            conn.execute(
                "INSERT INTO events(ts,bot_id,session_id,kind,action,note,turn_id) VALUES (?,?,?,?,?,?,?)",
                (int(evt.get("ts") or time.time()), bot_id, session_id,
                 str(evt.get("kind") or ""), str(evt.get("action") or ""),
                 str(evt.get("note") or "")[:500], str(evt.get("turn_id") or "")),
            )
            conn.commit()
    except Exception:
        return

def record_message(root: str | Path, bot_id: str, session_id: str, rec: dict) -> None:
    try:
        import json
        with _lock(root):
            conn = connect(root)
            conn.execute(
                """INSERT OR REPLACE INTO messages
                   (id,bot_id,session_id,ts,dir,status,sender_id,sender_name,text,media_json,turn_id,kind)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (str(rec.get("id") or ""), bot_id, session_id, int(rec.get("ts") or 0),
                 str(rec.get("dir") or ""), str(rec.get("status") or ""),
                 str(rec.get("sender_id") or ""), str(rec.get("sender_name") or ""),
                 str(rec.get("post_text") or rec.get("raw_text") or ""),
                 json.dumps(rec.get("media") or [], ensure_ascii=False),
                 str(rec.get("turn_id") or ""), str(rec.get("kind") or "chat")),
            )
            conn.commit()
    except Exception:
        return

def stats(root: str | Path) -> dict:
    try:
        with _lock(root):
            conn = connect(root)
            turns = conn.execute("SELECT COUNT(*) c, COALESCE(SUM(input_tokens),0) i, COALESCE(SUM(output_tokens),0) o FROM turns").fetchone()
            events = conn.execute("SELECT COUNT(*) c FROM events").fetchone()
            messages = conn.execute("SELECT COUNT(*) c FROM messages").fetchone()
            return {"turns": turns["c"], "input_tokens": turns["i"],
                    "output_tokens": turns["o"], "events": events["c"], "messages": messages["c"]}
    except Exception:
        return {"turns": 0, "input_tokens": 0, "output_tokens": 0, "events": 0, "messages": 0}

def recent_turns(root: str | Path, limit: int = 20) -> list[dict]:
    try:
        conn = connect(root)
        rows = conn.execute(
            "SELECT * FROM turns ORDER BY ts DESC LIMIT ?", (max(1, min(limit, 200)),)
        ).fetchall()
        return [dict(r) for r in rows]
    except Exception:
        return []
