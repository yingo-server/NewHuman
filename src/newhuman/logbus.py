from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

CHANNELS = ("main", "post", "chat", "security", "publish", "llm", "system")
CHANNEL_LABEL = {
    "main": "MAIN",
    "post": "POST",
    "chat": "CHAT",
    "security": "SEC ",
    "publish": "PUB ",
    "llm": "LLM ",
    "system": "SYS ",
}


def _ts() -> str:
    return datetime.now(tz=timezone.utc).strftime("%H:%M:%S")


class LogBus:
    """Per-group JSONL logs. One file per group, channel carried as a field.

    Storage: <root>/<group_id>.jsonl
    Views:   mixed (all groups), single group, single channel.
    """

    def __init__(self, root: str = "data/logs", keep: int = 5000):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.keep = keep
        self._lock = threading.Lock()

    def path(self, group_id: str) -> Path:
        safe = "".join(c for c in group_id if c.isalnum() or c in "-_.") or "_"
        return self.root / f"{safe}.jsonl"

    def emit(
        self,
        group_id: str,
        channel: str,
        message: str,
        level: str = "INFO",
        **extra: Any,
    ) -> None:
        if channel not in CHANNELS:
            channel = "system"
        record = {
            "ts": _ts(),
            "group": group_id,
            "channel": channel,
            "level": level,
            "msg": message,
        }
        if extra:
            record.update(extra)
        line = json.dumps(record, ensure_ascii=False)
        with self._lock:
            target = self.path(group_id)
            with target.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
            self._trim(target)

    def _trim(self, target: Path) -> None:
        try:
            if target.stat().st_size < 2_000_000:
                return
            lines = target.read_text(encoding="utf-8").splitlines()
            if len(lines) > self.keep:
                target.write_text("\n".join(lines[-self.keep :]) + "\n", encoding="utf-8")
        except Exception:
            pass

    def groups(self) -> list[str]:
        return sorted(p.stem for p in self.root.glob("*.jsonl"))

    def read(
        self,
        group_id: str | None = None,
        channel: str | None = None,
        limit: int = 50,
    ) -> list[dict]:
        files = [self.path(group_id)] if group_id else sorted(self.root.glob("*.jsonl"))
        out: list[dict] = []
        for f in files:
            if not f.exists():
                continue
            try:
                for line in f.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    try:
                        rec = json.loads(line)
                    except Exception:
                        continue
                    if channel and rec.get("channel") != channel:
                        continue
                    out.append(rec)
            except Exception:
                continue
        out.sort(key=lambda r: r.get("ts", ""))
        return out[-limit:]

    def tail(
        self,
        group_id: str | None = None,
        channel: str | None = None,
        limit: int = 50,
    ) -> Iterator[str]:
        for rec in self.read(group_id=group_id, channel=channel, limit=limit):
            yield format_line(rec)

    def clear(self, group_id: str) -> bool:
        p = self.path(group_id)
        if p.exists():
            p.unlink()
            return True
        return False


def format_line(rec: dict) -> str:
    chan = CHANNEL_LABEL.get(rec.get("channel", "system"), "SYS ")
    grp_raw = str(rec.get("group", "-"))
    grp = grp_raw if len(grp_raw) <= 14 else grp_raw[:8] + "…"
    lvl = rec.get("level", "INFO")
    msg = rec.get("msg", "")
    extras = {
        k: v
        for k, v in rec.items()
        if k not in {"ts", "group", "channel", "level", "msg"}
    }
    tail = ""
    if extras:
        parts = []
        for k, v in extras.items():
            sv = str(v)
            if len(sv) > 42:
                sv = sv[:39] + "…"
            parts.append(f"{k}={sv}")
        tail = "  " + " ".join(parts)
    return f"{rec.get('ts', '--:--:--')} [{chan}] {grp:<14} {lvl:<5} {msg}{tail}"
