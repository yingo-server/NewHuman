# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
from __future__ import annotations

import time
import uuid
from pathlib import Path

from newhuman.store.jsonio import (
    append_json_list,
    ensure_dir,
    read_json,
    update_json,
    write_json,
)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def now_ts() -> int:
    return int(time.time())


def today() -> str:
    return time.strftime("%Y-%m-%d")


class Repo:
    """Single access point for every JSON file on disk."""

    def __init__(self, root: str = "data"):
        self.root = Path(root)
        ensure_dir(self.root)
        ensure_dir(self.root / "groups")
        ensure_dir(self.root / "prompts")

    # ---------- paths ----------
    def gdir(self, gid: str) -> Path:
        p = self.root / "groups" / gid
        ensure_dir(p)
        ensure_dir(p / "memos" / "pending")
        ensure_dir(p / "memos" / "resolved")
        return p

    def index_path(self) -> Path:
        return self.root / "index.json"

    def stats_path(self) -> Path:
        return self.root / "stats.json"

    # ---------- groups ----------
    def groups(self) -> list[dict]:
        data = read_json(self.index_path(), {"schema": 1, "groups": []})
        return data.get("groups", [])

    def group_ids(self) -> list[str]:
        return [g["group_id"] for g in self.groups()]

    def ensure_group(self, gid: str, protocol: str = "unknown") -> dict:
        meta_path = self.gdir(gid) / "group.json"
        if not meta_path.exists():
            write_json(
                meta_path,
                {
                    "schema": 1,
                    "group_id": gid,
                    "note": "",
                    "protocol": protocol,
                    "enabled": True,
                    "connected_at": now_ts(),
                    "memo_unread": 0,
                },
            )
            self._index_upsert(gid, protocol)
        return read_json(meta_path, {})

    def group_meta(self, gid: str) -> dict:
        meta = read_json(self.gdir(gid) / "group.json", None)
        return meta or self.ensure_group(gid)

    def set_note(self, gid: str, note: str) -> dict:
        self.ensure_group(gid)
        return update_json(self.gdir(gid) / "group.json", {}, lambda d: d.update(note=note))

    def _index_upsert(self, gid: str, protocol: str) -> None:
        def mutate(data):
            items = data.setdefault("groups", [])
            for item in items:
                if item["group_id"] == gid:
                    break
            else:
                items.append(
                    {
                        "group_id": gid,
                        "note": "",
                        "protocol": protocol,
                        "connected_at": now_ts(),
                        "last_active_at": 0,
                        "in_count": 0,
                        "out_count": 0,
                        "usage": {"input_tokens": 0, "output_tokens": 0},
                    }
                )

        update_json(self.index_path(), {"schema": 1, "groups": []}, mutate)

    def touch_index(self, gid: str, in_count: int = 0, out_count: int = 0, usage: dict | None = None) -> None:
        def mutate(data):
            for item in data.setdefault("groups", []):
                if item["group_id"] != gid:
                    continue
                item["last_active_at"] = now_ts()
                item["in_count"] += in_count
                item["out_count"] += out_count
                if usage:
                    u = item.setdefault("usage", {"input_tokens": 0, "output_tokens": 0})
                    u["input_tokens"] += usage.get("input_tokens", 0)
                    u["output_tokens"] += usage.get("output_tokens", 0)
                return

        update_json(self.index_path(), {"schema": 1, "groups": []}, mutate)

    # ---------- messages ----------
    def message_path(self, gid: str) -> Path:
        return self.gdir(gid) / "message.json"

    def add_in(self, gid: str, turn_id: str | None, sender_id: str, sender_name: str,
               text: str, rate_limited: bool = False) -> dict:
        rec = {
            "id": new_id("msg"),
            "ts": now_ts(),
            "turn_id": turn_id,
            "dir": "in",
            "sender_id": sender_id,
            "sender_name": sender_name,
            "raw_text": text,
            "kind": "chat",
            "rate_limited": rate_limited,
        }
        append_json_list(self.message_path(gid), "records", rec)
        return rec

    def add_out(self, gid: str, turn_id: str | None, status: str, kind: str,
                trigger_ids: list[str], raw_text: str, post_text: str | None = None,
                reason: str = "") -> dict:
        rec = {
            "id": new_id("msg"),
            "ts": now_ts(),
            "turn_id": turn_id,
            "dir": "out",
            "status": status,
            "kind": kind,
            "trigger_ids": trigger_ids,
            "raw_text": raw_text,
            "post_text": post_text,
            "reason": reason,
        }
        append_json_list(self.message_path(gid), "records", rec)
        return rec

    def messages(self, gid: str, limit: int = 200) -> list[dict]:
        data = read_json(self.message_path(gid), {"schema": 1, "records": []})
        return data.get("records", [])[-limit:]

    def recent_context(self, gid: str, limit: int = 12) -> list[str]:
        out: list[str] = []
        for rec in self.messages(gid, 200)[-limit * 2:]:
            if rec["dir"] == "in":
                mark = "（限流）" if rec.get("rate_limited") else ""
                out.append(f"{rec['sender_name']}({rec['sender_id'][-4:]}){mark}: {rec['raw_text']}")
            else:
                if rec["status"] == "refused":
                    continue
                out.append(f"我: {rec.get('post_text') or rec.get('raw_text')}")
        return out[-limit:]

    def own_published(self, gid: str, limit: int = 12) -> list[str]:
        texts = [
            r.get("post_text") or r.get("raw_text")
            for r in self.messages(gid, 300)
            if r["dir"] == "out" and r["status"] in ("sent", "replaced") and r.get("kind") == "chat"
        ]
        return [t for t in texts if t][-limit:]

    # ---------- dialogue ----------
    def dialogue_path(self, gid: str) -> Path:
        return self.gdir(gid) / "dialogue.json"

    def dialogue(self, gid: str, limit: int = 50) -> list[dict]:
        data = read_json(self.dialogue_path(gid), {"schema": 1, "entries": []})
        return data.get("entries", [])[-limit:]

    def append_dialogue(self, gid: str, role: str, text: str, memo_id: str | None = None) -> dict:
        entry = {"id": new_id("entry"), "ts": now_ts(), "role": role,
                 "text": text, "memo_id": memo_id}
        append_json_list(self.dialogue_path(gid), "entries", entry)
        return entry

    # ---------- post dialogue ----------
    def post_path(self, gid: str) -> Path:
        return self.gdir(gid) / "post_dialogue.json"

    def append_post_turn(self, gid: str, record: dict) -> None:
        append_json_list(self.post_path(gid), "turns", record, limit=200)

    # ---------- debug ----------
    def debug_append(self, gid: str, turn: dict) -> None:
        path = self.gdir(gid) / f"debug-{today()}.json"
        append_json_list(path, "turns", turn)

    # ---------- security ----------
    def security(self, gid: str) -> dict:
        return read_json(self.gdir(gid) / "security.json",
                         {"schema": 1, "group_id": gid, "events": [], "filtered": []})

    def add_security_event(self, gid: str, evt: dict) -> None:
        evt = {"id": new_id("evt"), "ts": now_ts(), **evt}
        append_json_list(self.gdir(gid) / "security.json", "events", evt)

    def set_filtered(self, gid: str, sender_id: str, until: int | None, level: str) -> None:
        def mutate(data):
            items = [x for x in data.setdefault("filtered", []) if x.get("sender_id") != sender_id]
            if until:
                items.append({"sender_id": sender_id, "until": until, "level": level})
            data["filtered"] = items

        update_json(self.gdir(gid) / "security.json",
                    {"schema": 1, "group_id": gid, "events": [], "filtered": []}, mutate)

    def filtered_until(self, gid: str, sender_id: str) -> int:
        for item in self.security(gid).get("filtered", []):
            if item.get("sender_id") == sender_id:
                return int(item.get("until", 0))
        return 0

    # ---------- stats ----------
    def add_stats(self, gid: str, in_count: int = 0, out_count: int = 0, usage: dict | None = None) -> None:
        path = self.gdir(gid) / "stats.json"

        def mutate(data):
            data["day"] = today()
            data["in_count"] = data.get("in_count", 0) + in_count
            data["out_count"] = data.get("out_count", 0) + out_count
            u = data.setdefault("usage", {"input_tokens": 0, "output_tokens": 0})
            if usage:
                u["input_tokens"] = u.get("input_tokens", 0) + usage.get("input_tokens", 0)
                u["output_tokens"] = u.get("output_tokens", 0) + usage.get("output_tokens", 0)
            data["updated_at"] = now_ts()

        update_json(path, {"schema": 1, "day": today(), "in_count": 0, "out_count": 0,
                           "usage": {"input_tokens": 0, "output_tokens": 0}}, mutate)
        self.touch_index(gid, in_count, out_count, usage)

    def count_messages(self, gid: str) -> dict:
        records = self.messages(gid, 100000)
        return {
            "in_count": sum(1 for r in records if r["dir"] == "in"),
            "out_count": sum(1 for r in records if r["dir"] == "out" and r["status"] != "refused"),
        }

    def group_stats(self, gid: str) -> dict:
        return read_json(self.gdir(gid) / "stats.json",
                         {"schema": 1, "day": today(), "in_count": 0, "out_count": 0,
                          "usage": {"input_tokens": 0, "output_tokens": 0}})

    def flush_global_stats(self) -> dict:
        groups: dict[str, dict] = {}
        total = {"in_count": 0, "out_count": 0,
                 "usage": {"input_tokens": 0, "output_tokens": 0}}
        for gid in self.group_ids():
            s = self.group_stats(gid)
            counts = self.count_messages(gid)
            groups[gid] = {
                "in_count": counts["in_count"],
                "out_count": counts["out_count"],
                "usage": s.get("usage", {"input_tokens": 0, "output_tokens": 0}),
            }
            total["in_count"] += counts["in_count"]
            total["out_count"] += counts["out_count"]
            total["usage"]["input_tokens"] += s.get("usage", {}).get("input_tokens", 0)
            total["usage"]["output_tokens"] += s.get("usage", {}).get("output_tokens", 0)
        data = {"schema": 1, "day": today(), **total, "groups": groups, "updated_at": now_ts()}
        write_json(self.stats_path(), data)
        return data

    # ---------- memos ----------
    def create_memo(self, gid: str, severity: str, category: str, reason: str,
                    suggested: str, turn_id: str | None) -> dict:
        memo = {
            "schema": 1,
            "id": new_id("memo"),
            "group_id": gid,
            "group_note": self.group_meta(gid).get("note", ""),
            "ts": now_ts(),
            "severity": severity,
            "category": category,
            "reason": reason,
            "suggested": suggested,
            "status": "pending",
            "read": False,
            "turn_id": turn_id,
        }
        write_json(self.gdir(gid) / "memos" / "pending" / f"{memo['id']}.json", memo)
        update_json(self.gdir(gid) / "group.json", {}, lambda d: d.update(
            memo_unread=d.get("memo_unread", 0) + 1))
        return memo

    def memos(self, gid: str, status: str = "pending") -> list[dict]:
        folder = self.gdir(gid) / "memos" / status
        items = []
        for p in sorted(folder.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
            data = read_json(p, None)
            if data:
                items.append(data)
        return items

    def all_pending_memos(self) -> list[dict]:
        out = []
        for gid in self.group_ids():
            out.extend(self.memos(gid, "pending"))
        return sorted(out, key=lambda m: m.get("ts", 0), reverse=True)

    def memo(self, gid: str, memo_id: str, status: str = "pending") -> dict | None:
        return read_json(self.gdir(gid) / "memos" / status / f"{memo_id}.json", None)

    def mark_memo_read(self, gid: str) -> int:
        count = 0
        unread = 0
        for memo in self.memos(gid, "pending"):
            path = self.gdir(gid) / "memos" / "pending" / f"{memo['id']}.json"
            if not memo.get("read"):
                memo["read"] = True
                write_json(path, memo)
                count += 1
        for memo in self.memos(gid, "pending"):
            if not memo.get("read"):
                unread += 1
        update_json(self.gdir(gid) / "group.json", {}, lambda d: d.update(memo_unread=unread))
        return count

    def resolve_memo(self, gid: str, memo_id: str, status: str, suggested: str | None = None) -> dict | None:
        memo = self.memo(gid, memo_id)
        if not memo:
            return None
        if suggested is not None:
            memo["suggested"] = suggested
        memo["status"] = status
        write_json(self.gdir(gid) / "memos" / "resolved" / f"{memo_id}.json", memo)
        try:
            (self.gdir(gid) / "memos" / "pending" / f"{memo_id}.json").unlink()
        except OSError:
            pass
        unread = sum(1 for m in self.memos(gid, "pending") if not m.get("read"))
        update_json(self.gdir(gid) / "group.json", {}, lambda d: d.update(memo_unread=unread))
        return memo
