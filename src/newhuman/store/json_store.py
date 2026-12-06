from __future__ import annotations

import json
import tempfile
import threading
from datetime import datetime, timezone
from os import fdopen as os_fdopen, replace as os_replace, unlink as os_unlink
from pathlib import Path
from typing import Any
from uuid import uuid4

from newhuman.domain.events import PublishedMessage, now_ts
from newhuman.domain.persona import Persona

class JsonStore:
    """Tiny JSON persistence. Framework-grade, not production-grade."""

    def __init__(self, path: str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        if not self.path.exists():
            self._write({"groups": {}})

    def _read(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"groups": {}}
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return {"groups": {}}

    def _write(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix="newhuman-", suffix=".json", dir=str(self.path.parent))
        try:
            with os_fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os_replace(tmp_name, self.path)
        except Exception:
            try:
                os_unlink(tmp_name)
            except Exception:
                pass
            raise

    def ensure_group(self, group_id: str) -> dict[str, Any]:
        """Create the group record on disk if it does not exist yet."""
        with self._lock:
            data = self._read()
            groups = data.setdefault("groups", {})
            g = groups.setdefault(
                group_id,
                {
                    "main_dialogue": [],
                    "chat_memory": [],
                    "published": [],
                    "corrections": [],
                    "post_decisions": [],
                    "security_states": {},
                },
            )
            self._write(data)
            return g

    def group(self, group_id: str) -> dict[str, Any]:
        with self._lock:
            data = self._read()
            groups = data.setdefault("groups", {})
            return groups.setdefault(
                group_id,
                {
                    "main_dialogue": [],
                    "chat_memory": [],
                    "published": [],
                    "corrections": [],
                    "post_decisions": [],
                    "security_states": {},
                },
            )

    def append_main_dialogue(self, group_id: str, role: str, text: str) -> None:
        with self._lock:
            data = self._read()
            g = data.setdefault("groups", {}).setdefault(group_id, {})
            g.setdefault("main_dialogue", []).append(
                {"role": role, "text": text, "timestamp": now_ts()}
            )
            self._trim(g, "main_dialogue", 400)
            self._write(data)

    def main_dialogue(self, group_id: str, limit: int = 30) -> list[dict[str, Any]]:
        return self.group(group_id).get("main_dialogue", [])[-limit:]

    def get_security_state(self, group_id: str, user_id: str):
        from newhuman.security.manager import AccountSecurityState

        raw = self.group(group_id).get("security_states", {}).get(user_id)
        if raw:
            return AccountSecurityState.model_validate(raw)
        return AccountSecurityState(group_id=group_id, user_id=user_id)

    def save_security_state(self, state) -> None:
        with self._lock:
            data = self._read()
            g = data.setdefault("groups", {}).setdefault(state.group_id, {})
            g.setdefault("security_states", {})[state.user_id] = state.model_dump()
            self._write(data)

    def save_raw_message(self, event) -> None:
        with self._lock:
            data = self._read()
            g = data.setdefault("groups", {}).setdefault(event.group_id, {})
            buf = g.setdefault("chat_memory", [])
            # skip verbatim duplicates from the same sender (replay / retest noise)
            if any(x.get("sender_id") == event.sender_id and x.get("text") == event.text
                   for x in buf[-20:]):
                self._write(data)
                return
            buf.append(
                {
                    "id": uuid4().hex,
                    "group_id": event.group_id,
                    "sender_id": event.sender_id,
                    "text": event.text,
                    "timestamp": event.timestamp,
                    "metadata": event.metadata,
                }
            )
            self._trim(g, "chat_memory", 300)
            self._write(data)

    def get_persona(self, group_id: str) -> Persona | None:
        raw = self.group(group_id).get("persona")
        if not raw:
            return None
        return Persona.model_validate(raw)

    def save_persona(self, group_id: str, persona: Persona, operator: str, command: str) -> None:
        with self._lock:
            data = self._read()
            g = data.setdefault("groups", {}).setdefault(group_id, {})
            g["persona"] = persona.model_dump()
            g.setdefault("persona_history", []).append(
                {
                    "id": uuid4().hex,
                    "version": persona.version,
                    "persona": persona.model_dump(),
                    "operator": operator,
                    "command": command,
                }
            )
            self._write(data)

    def add_correction(self, group_id: str, text: str) -> None:
        with self._lock:
            data = self._read()
            g = data.setdefault("groups", {}).setdefault(group_id, {})
            g.setdefault("corrections", []).append(
                {"id": uuid4().hex, "text": text, "active": True}
            )
            self._write(data)

    def active_corrections(self, group_id: str) -> list[str]:
        return [c["text"] for c in self.group(group_id).get("corrections", []) if c.get("active")]

    def recent_chat(self, group_id: str, limit: int = 12) -> list[str]:
        """Persisted group chat context, survives restarts."""
        items = self.group(group_id).get("chat_memory", [])
        return [f"{x.get('sender_id','')}: {x.get('text','')}" for x in items[-limit:]]

    def append_test_turn(self, group_id: str, payload: dict) -> None:
        with self._lock:
            data = self._read()
            g = data.setdefault("groups", {}).setdefault(group_id, {})
            g.setdefault("test_history", []).append(payload)
            self._trim(g, "test_history", 200)
            self._write(data)

    def test_history(self, group_id: str, limit: int = 50) -> list[dict]:
        return self.group(group_id).get("test_history", [])[-limit:]

    def recent_published(self, group_id: str, limit: int = 10) -> list[str]:
        items = self.group(group_id).get("published", [])
        return [x["text"] for x in reversed(items[-limit:])]

    def append_published(self, msg: PublishedMessage) -> None:
        with self._lock:
            data = self._read()
            g = data.setdefault("groups", {}).setdefault(msg.group_id, {})
            g.setdefault("published", []).append(
                {
                    "id": msg.id,
                    "text": msg.text,
                    "candidate_id": msg.candidate_id,
                    "timestamp": msg.timestamp,
                }
            )
            self._trim(g, "published", 500)
            self._write(data)

    def save_decision(self, result) -> None:
        with self._lock:
            data = self._read()
            g = data.setdefault("groups", {}).setdefault(result.group_id, {})
            g.setdefault("post_decisions", []).append(
                {
                    "id": uuid4().hex,
                    "candidate_id": result.candidate_id,
                    "decision": result.decision.value,
                    "final_text": result.final_text,
                    "reason": result.reason,
                    "created_at": result.created_at,
                }
            )
            self._trim(g, "post_decisions", 500)
            self._write(data)

    @staticmethod
    def _trim(group: dict[str, Any], key: str, maxlen: int) -> None:
        items = group.setdefault(key, [])
        if len(items) > maxlen:
            del items[: len(items) - maxlen]


# stdlib aliases kept local to avoid importing os globally in the module body.
from os import fdopen as os_fdopen, replace as os_replace, unlink as os_unlink  # noqa: E402
