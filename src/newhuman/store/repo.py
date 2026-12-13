# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
"""Persistence layer.

Every group lives under one bot, so a group that hosts several bots keeps
several fully isolated contexts:

    data/
      runtime.json                 first_run_at, last_start_at, starts
      bots/<bot_id>/bot.json       bot config (secrets stay in env)
      bots/<bot_id>/index.json     groups this bot has seen
      bots/<bot_id>/groups/<group_id>/{group,dialogue,post_dialogue,message,...}
      stats.json                   global aggregate, refreshed every 5 minutes
"""
from __future__ import annotations

import json
import os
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


def safe(name: str) -> str:
    """Filesystem-safe directory name for an external identifier.

    Dots are kept for normal ids, but dot-only names and ".." must never
    survive: they would escape the per-bot directory.
    """
    out = "".join(c if (c.isalnum() or c in "-_.") else "_" for c in str(name))
    out = out.replace("..", "_").strip(".")
    return out[:96] or "_"


class Repo:
    """All disk access for one bot. Groups of different bots never share state."""

    def __init__(self, root: str = "data", bot_id: str = "default"):
        self.root = Path(root)
        self.bot_id = bot_id
        self.bot_dir = self.root / "bots" / safe(bot_id)
        legacy = self.bot_dir / "groups"
        self.sessions_dir = self.bot_dir / "sessions"
        # v0.4 stored group state under groups/. Sessions are the superset now.
        if legacy.exists() and not self.sessions_dir.exists():
            legacy.rename(self.sessions_dir)
        ensure_dir(self.sessions_dir)
        self.groups_dir = self.sessions_dir

    # ---------- runtime ----------
    @property
    def runtime_path(self) -> Path:
        return self.root / "runtime.json"

    def record_boot(self) -> dict:
        """Stamp first ever run, latest start and total starts."""
        def mutate(data):
            data.setdefault("first_run_at", now_ts())
            data["last_start_at"] = now_ts()
            data["starts"] = data.get("starts", 0) + 1

        return update_json(self.runtime_path, {"schema": 1}, mutate)

    def runtime(self) -> dict:
        data = read_json(self.runtime_path, {"schema": 1})
        first = data.get("first_run_at")
        last = data.get("last_start_at")
        return {
            "first_run_at": first,
            "last_start_at": last,
            "starts": data.get("starts", 0),
            "uptime_seconds": max(0, now_ts() - last) if last else 0,
            "age_seconds": max(0, now_ts() - first) if first else 0,
        }

    # ---------- paths ----------
    def gdir(self, gid: str) -> Path:
        p = self.groups_dir / safe(gid)
        ensure_dir(p)
        ensure_dir(p / "memos" / "pending")
        ensure_dir(p / "memos" / "resolved")
        return p

    def index_path(self) -> Path:
        return self.bot_dir / "index.json"

    def stats_path(self) -> Path:
        return self.root / "stats.json"

    # ---------- groups ----------
    def groups(self) -> list[dict]:
        data = read_json(self.index_path(), {"schema": 1, "groups": []})
        out = []
        for item in data.get("groups", []):
            out.append({**item, "session_id": item.get("session_id") or item.get("group_id"),
                        "kind": item.get("kind") or "group"})
        return out

    def sessions(self) -> list[dict]:
        return self.groups()

    def group_ids(self) -> list[str]:
        return [g["group_id"] for g in self.groups()]

    def ensure_group(self, gid: str, protocol: str = "unknown", kind: str = "group") -> dict:
        if kind == "group" and str(gid).startswith("dm_"):
            kind = "private"
        meta_path = self.gdir(gid) / "group.json"
        if not meta_path.exists():
            write_json(
                meta_path,
                {
                    "schema": 1,
                    "bot_id": self.bot_id,
                    "session_id": gid,
                    "group_id": gid,
                    "kind": kind,
                    "note": "",
                    "protocol": protocol,
                    "enabled": True,
                    "connected_at": now_ts(),
                    "memo_unread": 0,
                },
            )
            self._index_upsert(gid, protocol, kind)
        return read_json(meta_path, {})

    def group_meta(self, gid: str) -> dict:
        meta = read_json(self.gdir(gid) / "group.json", None)
        return meta or self.ensure_group(gid)

    def set_note(self, gid: str, note: str) -> dict:
        self.ensure_group(gid)
        return update_json(self.gdir(gid) / "group.json", {}, lambda d: d.update(note=note))

    def _index_upsert(self, gid: str, protocol: str, kind: str = "group") -> None:
        def mutate(data):
            items = data.setdefault("groups", [])
            for item in items:
                if item["group_id"] == gid:
                    return
            items.append(
                {
                    "group_id": gid,
                    "session_id": gid,
                    "kind": kind,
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

    def touch_index(self, gid: str, in_count: int = 0, out_count: int = 0,
                    usage: dict | None = None) -> None:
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
               text: str, rate_limited: bool = False, media: list[dict] | None = None) -> dict:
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
        if media:
            rec["media"] = media
        append_json_list(self.message_path(gid), "records", rec)
        try:
            from newhuman.infra.db import record_message
            record_message(self.root, self.bot_id, gid, rec)
        except Exception:
            pass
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
        try:
            from newhuman.infra.db import record_message
            record_message(self.root, self.bot_id, gid, rec)
        except Exception:
            pass
        return rec

    def messages(self, gid: str, limit: int = 200) -> list[dict]:
        data = read_json(self.message_path(gid), {"schema": 1, "records": []})
        return data.get("records", [])[-limit:]

    def messages_page(self, gid: str, offset: int = 0, limit: int = 200,
                      query: str = "") -> dict:
        """Paginate newest-first with an optional case-insensitive text search.

        ``offset`` counts from the newest record. Returns the selected page and
        the total number of matching records so the UI can page without loading
        the entire history into the browser.
        """
        data = read_json(self.message_path(gid), {"schema": 1, "records": []})
        records = data.get("records", [])
        if query:
            q = query.casefold()
            records = [r for r in records if q in str(
                r.get("raw_text") or r.get("post_text") or r.get("reason") or ""
            ).casefold()
                or q in str(r.get("sender_name") or r.get("sender_id") or "").casefold()]
        total = len(records)
        newest_first = list(reversed(records))
        start = max(0, offset)
        page = newest_first[start:start + max(1, limit)]
        return {"records": list(reversed(page)), "total": total, "offset": start, "limit": limit}

    def recent_context(self, gid: str, limit: int = 12) -> list[str]:
        out: list[str] = []
        sent = {"sent", "replaced", "sent_fast", "partial", "partial_fast"}
        for rec in self.messages(gid, 200)[-limit * 2:]:
            if rec["dir"] == "in":
                out.append(f"{rec['sender_name']}({rec['sender_id'][-4:]})：{rec['raw_text']}")
            elif rec.get("status") in sent:
                out.append(f"我：{rec.get('post_text') or rec.get('raw_text')}")
        return out[-limit:]

    def own_published(self, gid: str, limit: int = 12) -> list[str]:
        texts = [
            r.get("post_text") or r.get("raw_text")
            for r in self.messages(gid, 300)
            if r["dir"] == "out"
            and r["status"] in ("sent", "replaced", "sent_fast", "partial", "partial_fast")
            and r.get("kind") == "chat"
            and not r.get("style_negative")
        ]
        return [t for t in texts if t][-limit:]

    def mark_style_negative(self, gid: str, turn_id: str) -> None:
        """Exclude a sent-fast turn from future style samples."""
        def mutate(data):
            for rec in data.get("records", []):
                if rec.get("dir") == "out" and rec.get("turn_id") == turn_id:
                    rec["style_negative"] = True
        update_json(self.message_path(gid), {"schema": 1, "records": []}, mutate)

    # ---------- dialogue ----------
    def dialogue_path(self, gid: str) -> Path:
        return self.gdir(gid) / "dialogue.json"

    def dialogue(self, gid: str, limit: int = 50) -> list[dict]:
        data = read_json(self.dialogue_path(gid), {"schema": 1, "entries": []})
        return data.get("entries", [])[-limit:]

    def append_dialogue(self, gid: str, role: str, text: str,
                        memo_id: str | None = None) -> dict:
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
        try:
            from newhuman.infra.db import record_turn
            record_turn(self.root, self.bot_id, gid, turn)
        except Exception:
            pass

    # ---------- security ----------
    def security_path(self, gid: str) -> Path:
        return self.gdir(gid) / "security.json"

    def security(self, gid: str) -> dict:
        return read_json(self.security_path(gid),
                         {"schema": 1, "group_id": gid, "events": [], "filtered": []})

    def add_security_event(self, gid: str, evt: dict) -> None:
        evt = {"id": new_id("evt"), "ts": now_ts(), **evt}
        append_json_list(self.security_path(gid), "events", evt)
        try:
            from newhuman.infra.db import record_event
            record_event(self.root, self.bot_id, gid, evt)
        except Exception:
            pass

    def set_filtered(self, gid: str, sender_id: str, until: int | None, level: str) -> None:
        def mutate(data):
            items = [x for x in data.setdefault("filtered", []) if x.get("sender_id") != sender_id]
            if until:
                items.append({"sender_id": sender_id, "until": until, "level": level})
            data["filtered"] = items

        update_json(self.security_path(gid),
                    {"schema": 1, "group_id": gid, "events": [], "filtered": []}, mutate)

    def filtered_until(self, gid: str, sender_id: str) -> int:
        for item in self.security(gid).get("filtered", []):
            if item.get("sender_id") == sender_id:
                return int(item.get("until", 0))
        return 0

    # ---------- stats ----------
    def add_stats(self, gid: str, in_count: int = 0, out_count: int = 0,
                  usage: dict | None = None) -> None:
        path = self.gdir(gid) / "stats.json"
        day = today()

        def mutate(data):
            # Daily counters roll over at midnight; cumulative counters never reset.
            if data.get("day") != day:
                data["day"] = day
                data["day_in_count"] = 0
                data["day_out_count"] = 0
                data["day_usage"] = {"input_tokens": 0, "output_tokens": 0}
            data.setdefault("day_in_count", 0)
            data.setdefault("day_out_count", 0)
            data.setdefault("day_usage", {"input_tokens": 0, "output_tokens": 0})
            data["day_in_count"] += in_count
            data["day_out_count"] += out_count
            data["in_count"] = data.get("in_count", 0) + in_count
            data["out_count"] = data.get("out_count", 0) + out_count
            u = data.setdefault("usage", {"input_tokens": 0, "output_tokens": 0})
            d = data["day_usage"]
            if usage:
                u["input_tokens"] = u.get("input_tokens", 0) + usage.get("input_tokens", 0)
                u["output_tokens"] = u.get("output_tokens", 0) + usage.get("output_tokens", 0)
                d["input_tokens"] = d.get("input_tokens", 0) + usage.get("input_tokens", 0)
                d["output_tokens"] = d.get("output_tokens", 0) + usage.get("output_tokens", 0)
            data["updated_at"] = now_ts()

        update_json(path, {"schema": 2, "day": day, "day_in_count": 0, "day_out_count": 0,
                           "day_usage": {"input_tokens": 0, "output_tokens": 0},
                           "in_count": 0, "out_count": 0,
                           "usage": {"input_tokens": 0, "output_tokens": 0}}, mutate)
        self.touch_index(gid, in_count, out_count, usage)

    def count_messages(self, gid: str) -> dict:
        records = self.messages(gid, 100000)
        sent = {"sent", "replaced", "sent_fast", "partial", "partial_fast"}
        return {
            "in_count": sum(1 for r in records if r["dir"] == "in"),
            "out_count": sum(1 for r in records if r["dir"] == "out" and r.get("status") in sent),
        }

    def daily_stats(self, gid: str) -> dict:
        """Today's message counts and token usage, independent of stats rollover."""
        lt = time.localtime()
        start = int(time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1)))
        records = self.messages(gid, 100000)
        in_count = sum(1 for r in records if r.get("dir") == "in" and int(r.get("ts", 0)) >= start)
        out_count = sum(1 for r in records
                        if r.get("dir") == "out" and r.get("status") != "refused"
                        and int(r.get("ts", 0)) >= start)
        usage = {"input_tokens": 0, "output_tokens": 0}
        path = self.gdir(gid) / f"debug-{today()}.json"
        data = read_json(path, {"turns": []})
        for turn in data.get("turns", []):
            if int(turn.get("ts", 0)) < start:
                continue
            for step in turn.get("steps", []):
                u = step.get("usage") or {}
                if step.get("kind") == "llm":
                    usage["input_tokens"] += int(u.get("input_tokens", 0) or 0)
                    usage["output_tokens"] += int(u.get("output_tokens", 0) or 0)
        return {"in_count": in_count, "out_count": out_count, "usage": usage}

    def dashboard_metrics(self, gid: str, days: int = 7) -> dict:
        """Seven-day message/token series plus today's hourly shape."""
        records = self.messages(gid, 100000)
        lt = time.localtime()
        day_keys = []
        for offset in range(days - 1, -1, -1):
            d = time.localtime(time.time() - offset * 86400)
            day_keys.append(time.strftime("%Y-%m-%d", d))
        buckets = {d: {"date": d, "in_count": 0, "out_count": 0,
                       "input_tokens": 0, "output_tokens": 0} for d in day_keys}
        hourly = [0] * 24
        today_key = day_keys[-1]
        for rec in records:
            ts = int(rec.get("ts", 0) or 0)
            if not ts:
                continue
            key = time.strftime("%Y-%m-%d", time.localtime(ts))
            if key in buckets:
                if rec.get("dir") == "in":
                    buckets[key]["in_count"] += 1
                elif rec.get("status") != "refused":
                    buckets[key]["out_count"] += 1
            if key == today_key:
                hourly[time.localtime(ts).tm_hour] += 1
        for d in day_keys:
            data = read_json(self.gdir(gid) / f"debug-{d}.json", {"turns": []})
            for turn in data.get("turns", []):
                for step in turn.get("steps", []):
                    if step.get("kind") != "llm":
                        continue
                    u = step.get("usage") or {}
                    buckets[d]["input_tokens"] += int(u.get("input_tokens", 0) or 0)
                    buckets[d]["output_tokens"] += int(u.get("output_tokens", 0) or 0)
        return {"series": [buckets[d] for d in day_keys], "hourly": hourly}

    def group_stats(self, gid: str) -> dict:
        return read_json(self.gdir(gid) / "stats.json",
                         {"schema": 2, "day": today(), "day_in_count": 0, "day_out_count": 0,
                          "in_count": 0, "out_count": 0,
                          "day_usage": {"input_tokens": 0, "output_tokens": 0},
                          "usage": {"input_tokens": 0, "output_tokens": 0}})

    def analytics(self, gid: str) -> dict:
        """Derived metrics for one group: outcome rates, latency, hourly shape."""
        import json as _json
        from pathlib import Path as _Path

        turns: list[dict] = []
        for path in sorted(_Path(self.gdir(gid)).glob("debug-*.json")):
            try:
                turns.extend(_json.loads(path.read_text(encoding="utf-8")).get("turns", []))
            except Exception:
                continue

        total = len(turns)
        decided = {"pass": 0, "replace": 0, "refuse": 0}
        latency: list[int] = []
        hourly: dict[int, int] = {}
        by_model: dict[str, int] = {}
        by_category: dict[str, int] = {}

        for t in turns:
            ts = t.get("ts", 0)
            if ts:
                hour = time.localtime(ts).tm_hour
                hourly[hour] = hourly.get(hour, 0) + 1
            # older records stored the verdict on the turn itself
            legacy = t.get("decision")
            if legacy in decided:
                decided[legacy] += 1
            for step in t.get("steps", []):
                kind = step.get("kind")
                if kind in ("llm", "post"):
                    if kind == "llm":
                        m = step.get("model")
                        if m:
                            by_model[m] = by_model.get(m, 0) + 1
                    dur = step.get("duration_ms")
                    if isinstance(dur, int) and dur > 0:
                        latency.append(dur)
                if kind in ("final", "publish", "post"):
                    d = step.get("decision")
                    if d in decided and legacy not in decided:
                        decided[d] += 1
                    c = step.get("category")
                    if c:
                        by_category[c] = by_category.get(c, 0) + 1

        latency.sort()
        n = len(latency)
        return {
            "turns": total,
            "outcome": decided,
            "pass_rate": round(decided["pass"] / total, 3) if total else 0,
            "refuse_rate": round(decided["refuse"] / total, 3) if total else 0,
            "latency_ms": {
                "avg": round(sum(latency) / n) if n else 0,
                "p50": latency[n // 2] if n else 0,
                "p95": latency[min(n - 1, int(n * 0.95))] if n else 0,
            },
            "hourly": [hourly.get(h, 0) for h in range(24)],
            "by_model": by_model,
            "by_category": by_category,
        }

    def flush_global_stats(self) -> dict:
        """Aggregate every bot and every group into data/stats.json."""
        groups: dict[str, dict] = {}
        total = {"in_count": 0, "out_count": 0,
                 "usage": {"input_tokens": 0, "output_tokens": 0}}
        daily = {"in_count": 0, "out_count": 0,
                 "usage": {"input_tokens": 0, "output_tokens": 0}}
        day = today()
        for bot_id, repo in iter_bot_repos(self.root):
            for gid in repo.group_ids():
                s = repo.group_stats(gid)
                counts = repo.count_messages(gid)
                ds = repo.daily_stats(gid)
                key = f"{bot_id}/{gid}"
                groups[key] = {
                    "bot_id": bot_id,
                    "group_id": gid,
                    "in_count": counts["in_count"],
                    "out_count": counts["out_count"],
                    "usage": s.get("usage", {"input_tokens": 0, "output_tokens": 0}),
                    "today": ds,
                }
                total["in_count"] += counts["in_count"]
                total["out_count"] += counts["out_count"]
                total["usage"]["input_tokens"] += s.get("usage", {}).get("input_tokens", 0)
                total["usage"]["output_tokens"] += s.get("usage", {}).get("output_tokens", 0)
                daily["in_count"] += ds["in_count"]
                daily["out_count"] += ds["out_count"]
                daily["usage"]["input_tokens"] += ds["usage"]["input_tokens"]
                daily["usage"]["output_tokens"] += ds["usage"]["output_tokens"]
        data = {"schema": 2, "day": day, **total, "today": daily, "groups": groups,
                "updated_at": now_ts()}
        write_json(self.stats_path(), data)
        return data

    # ---------- memos ----------
    def create_memo(self, gid: str, severity: str, category: str, reason: str,
                    suggested: str, turn_id: str | None) -> dict:
        memo = {
            "schema": 1,
            "id": new_id("memo"),
            "bot_id": self.bot_id,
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

    def mark_memo_read(self, gid: str, memo_id: str | None = None) -> int:
        count = 0
        for memo in self.memos(gid, "pending"):
            if memo_id is not None and memo.get("id") != memo_id:
                continue
            if not memo.get("read"):
                memo["read"] = True
                write_json(self.gdir(gid) / "memos" / "pending" / f"{memo['id']}.json", memo)
                count += 1
        unread = sum(1 for m in self.memos(gid, "pending") if not m.get("read"))
        update_json(self.gdir(gid) / "group.json", {}, lambda d: d.update(memo_unread=unread))
        return count

    def resolve_memo(self, gid: str, memo_id: str, status: str,
                     suggested: str | None = None) -> dict | None:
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


# ---------- bot registry ----------

def bots_path(root: str | Path) -> Path:
    return Path(root) / "bots.json"


def load_bots(root: str = "data") -> list[dict]:
    data = read_json(bots_path(root), {"schema": 1, "bots": []})
    return data.get("bots", [])


def save_bots(root: str, bots: list[dict]) -> None:
    write_json(bots_path(root), {"schema": 1, "bots": bots, "updated_at": now_ts()})


def bot_env_path(root: str, bot_id: str) -> Path:
    return Path(root) / "bots" / f"{safe(bot_id)}.env"


def write_bot_secret(root: str, bot_id: str, app_secret: str) -> None:
    """Store one bot's secret in its own 0600 file, never in bots.json."""
    secret = app_secret.strip()
    if "\n" in secret or "\r" in secret:
        raise ValueError("bot secret must be single-line")
    path = bot_env_path(root, bot_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(f"QQ_APP_SECRET={secret}\n")
        fh.flush()
        os.fsync(fh.fileno())
    try:
        path.chmod(0o600)
    except OSError:
        pass


def read_bot_secret(root: str, bot: dict) -> str:
    """Read the explicitly stored bot secret. No process-environment fallback.

    The file is created by the bot form (or a one-time legacy migration in
    runner_official.bots_from_env), so copying data/ is enough to move hosts.
    """
    path = bot_env_path(root, bot.get("id", ""))
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("QQ_APP_SECRET="):
                value = line.split("=", 1)[1].strip()
                if value:
                    return value
    return ""


def upsert_bot(root: str, bot: dict) -> list[dict]:
    bots = load_bots(root)
    for i, existing in enumerate(bots):
        if existing["id"] == bot["id"]:
            merged = {**existing, **bot}
            if "secret_env" not in bot:
                merged.pop("secret_env", None)
            bots[i] = merged
            break
    else:
        bots.append(bot)
    save_bots(root, bots)
    return bots


def remove_bot(root: str, bot_id: str, purge_data: bool = False) -> bool:
    bots = load_bots(root)
    kept = [b for b in bots if b["id"] != bot_id]
    if len(kept) == len(bots):
        return False
    save_bots(root, kept)
    # Credentials must never outlive the registration, even when history is kept.
    try:
        bot_env_path(root, bot_id).unlink()
    except OSError:
        pass
    if purge_data:
        # history and vectors are otherwise left on disk forever
        import shutil
        target = Path(root) / "bots" / safe(bot_id)
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
    return True


def iter_bot_repos(root: str | Path) -> list[tuple[str, Repo]]:
    """One Repo per bot directory on disk, registered or not."""
    base = Path(root) / "bots"
    out: list[tuple[str, Repo]] = []
    if not base.exists():
        return out
    for d in sorted(base.iterdir()):
        if d.is_dir():
            out.append((d.name, Repo(str(root), d.name)))
    return out


def all_pending_memos(root: str = "data") -> list[dict]:
    out: list[dict] = []
    for _, repo in iter_bot_repos(root):
        out.extend(repo.all_pending_memos())
    return sorted(out, key=lambda m: m.get("ts", 0), reverse=True)
