from __future__ import annotations

from datetime import datetime
from typing import Any

from newhuman.runtime.router import Router


def _fmt_ts(ts: int) -> str:
    if not ts:
        return "-"
    try:
        return datetime.fromtimestamp(ts).strftime("%m-%d %H:%M")
    except Exception:
        return str(ts)


class WebAdmin:
    """Read-heavy admin API for the WebUI. All state comes from JSON repository."""

    def __init__(self, repository, security, settings, app=None):
        self.repository = repository
        self.security = security
        self.settings = settings
        self.app = app
        self.router = Router()

    def overview(self) -> dict[str, Any]:
        data = self.repository._read()
        groups = data.get("groups", {})
        items = []
        for gid, g in groups.items():
            published = g.get("published", [])
            decisions = g.get("post_decisions", [])
            sec = g.get("security_states", {})
            items.append(
                {
                    "group_id": gid,
                    "main_dialogue_count": len(g.get("main_dialogue", [])),
                    "chat_memory_count": len(g.get("chat_memory", [])),
                    "published_count": len(published),
                    "post_decisions_count": len(decisions),
                    "pass_count": sum(1 for d in decisions if d.get("decision") == "PASS"),
                    "refuse_count": sum(1 for d in decisions if d.get("decision") == "REFUSE"),
                    "locked_accounts": sum(1 for s in sec.values() if s.get("status") == "locked"),
                    "warned_accounts": sum(1 for s in sec.values() if s.get("status") == "warned"),
                }
            )
        return {
            "groups": [x["group_id"] for x in items],
            "group_stats": items,
            "config": {
                "main_model": self.settings.main_model,
                "post_model": self.settings.post_model,
                "edit_model": self.settings.edit_model,
                "state_path": self.settings.state_path,
                "edit_password_set": bool(self.settings.edit_password),
            },
        }

    def group(self, group_id: str) -> dict[str, Any]:
        g = self.repository.group(group_id)
        decisions = list(reversed(g.get("post_decisions", [])))
        published = list(reversed(g.get("published", [])))
        dialogue = list(g.get("main_dialogue", []))
        return {
            "group_id": group_id,
            "counts": {
                "main_dialogue": len(g.get("main_dialogue", [])),
                "chat_memory": len(g.get("chat_memory", [])),
                "published": len(published),
                "post_decisions": len(decisions),
                "test_history": len(g.get("test_history", [])),
            },
            "main_dialogue": [
                {
                    "role": x.get("role", ""),
                    "text": x.get("text", ""),
                    "time": _fmt_ts(x.get("timestamp", 0)),
                }
                for x in dialogue[:200]
            ],
            "published": [
                {
                    "text": x.get("text", ""),
                    "time": _fmt_ts(x.get("timestamp", 0)),
                    "candidate_id": x.get("candidate_id"),
                }
                for x in published[:200]
            ],
            "post_decisions": [
                {
                    "decision": x.get("decision", ""),
                    "category": x.get("category", ""),
                    "reason": x.get("reason", ""),
                    "final_text": x.get("final_text", ""),
                    "repair_type": x.get("repair_type", ""),
                    "time": _fmt_ts(x.get("created_at", 0)),
                    "candidate_id": x.get("candidate_id"),
                }
                for x in decisions[:200]
            ],
            "test_history": [
                {
                    "ts": x.get("ts", 0),
                    "time": _fmt_ts(x.get("ts", 0)),
                    "user": x.get("user", ""),
                    "input": x.get("input", ""),
                    "draft": x.get("draft", ""),
                    "thinking": x.get("thinking", ""),
                    "model": x.get("model", ""),
                    "candidate": x.get("candidate"),
                    "decision": x.get("decision", ""),
                    "category": x.get("category", ""),
                    "final": x.get("final", ""),
                    "reason": x.get("reason", ""),
                }
                for x in list(reversed(g.get("test_history", [])))[:120]
            ],
            "security_states": [
                {
                    "user_id": uid,
                    **state,
                }
                for uid, state in g.get("security_states", {}).items()
            ],
        }

    def get_post_prompt(self) -> dict[str, Any]:
        from newhuman.prompts.post_system import POST_SYSTEM
        from newhuman.store.prompt_store import PromptStore

        store = PromptStore(self.settings.prompt_dir)
        current = store.get(PromptStore.DEFAULT_POST, POST_SYSTEM)
        return {"text": current, "custom": store.path(PromptStore.DEFAULT_POST).exists()}

    def set_post_prompt(self, text: str) -> dict[str, Any]:
        from newhuman.store.prompt_store import PromptStore

        if not text or not text.strip():
            return {"ok": False, "error": "提示词不能为空"}
        PromptStore(self.settings.prompt_dir).set(PromptStore.DEFAULT_POST, text)
        return {"ok": True}

    def reset_post_prompt(self) -> dict[str, Any]:
        from newhuman.store.prompt_store import PromptStore

        PromptStore(self.settings.prompt_dir).reset(PromptStore.DEFAULT_POST)
        return {"ok": True}

    def logs(
        self,
        group: str = "",
        channel: str = "",
        level: str = "",
        q: str = "",
        limit: int = 200,
    ) -> dict[str, Any]:
        from newhuman.logbus import LogBus, format_line

        bus = LogBus(self.settings.log_dir)
        recs = bus.read(group_id=group or None, channel=channel or None, limit=5000)
        if level:
            recs = [r for r in recs if str(r.get("level", "")).upper() == level.upper()]
        if q:
            needle = q.lower()
            recs = [r for r in recs if needle in str(r.get("msg", "")).lower()]
        recs = recs[-max(1, min(limit, 1000)):]
        return {"lines": [format_line(r) for r in recs], "count": len(recs)}

    def unblock(self, group_id: str, user_id: str) -> bool:
        self.security.unblock(group_id, user_id)
        return True

    def create_group(self, group_id: str) -> dict[str, Any]:
        group_id = (group_id or "").strip()
        if not group_id:
            return {"ok": False, "error": "群 ID 不能为空"}
        if len(group_id) > 64:
            return {"ok": False, "error": "群 ID 太长"}
        existing = group_id in self.repository._read().get("groups", {})
        self.repository.ensure_group(group_id)
        return {"ok": True, "group_id": group_id, "created": not existing}

    def simulate(self, text: str, group_id: str, sender_id: str = "web-admin") -> dict[str, Any]:
        return self.turn(text, group_id, mode="chat", sender_id=sender_id)

    def post_log(self, group_id: str, n: int = 8) -> list[str]:
        try:
            from newhuman.logbus import LogBus

            bus = LogBus(self.settings.log_dir)
            return list(bus.tail(group_id=group_id, channel="post", limit=n))
        except Exception:
            return []

    def turn(
        self,
        text: str,
        group_id: str,
        mode: str = "chat",
        sender_id: str = "web",
    ) -> dict[str, Any]:
        """One turn from a trusted console source. mode=chat|edit."""
        if self.app is None:
            from newhuman.app import App

            self.app = App(self.settings)

        mode = (mode or "chat").lower()
        if mode == "edit":
            pwd = self.settings.edit_password
            if not pwd:
                return {"ok": False, "mode": mode, "error": "sys_edit 密码未配置"}
            payload = f"(sys_edit,passwd-{pwd}) {text}"
        else:
            mode = "chat"
            payload = f"(chat_mode) {text}"

        result = self.app.handle_text(
            payload, group_id=group_id, sender_id=sender_id, source="web"
        )
        data = result.model_dump() if hasattr(result, "model_dump") else str(result)
        return {
            "ok": True,
            "mode": mode,
            "result": data,
            "post_log": self.post_log(group_id),
            "main_dialogue": self.group(group_id)["main_dialogue"][:10],
        }
