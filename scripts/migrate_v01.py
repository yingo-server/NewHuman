from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from newhuman.store.repo import Repo  # noqa: E402


def migrate(root: str = "data") -> None:
    """Convert the old single-file state.json into per-group files."""
    old = Path(root) / "state.json"
    if not old.exists():
        print("no state.json, nothing to migrate")
        return
    data = json.loads(old.read_text(encoding="utf-8"))
    groups = data.get("groups", {})
    repo = Repo(root)
    for gid, g in groups.items():
        repo.ensure_group(gid, "migrated")
        for entry in g.get("main_dialogue", []):
            role = entry.get("role", "operator")
            repo.append_dialogue(
                gid,
                role if role in ("operator", "assistant", "system") else "operator",
                entry.get("text", ""),
            )
        for msg in g.get("chat_memory", []):
            repo.add_in(gid, None, msg.get("sender_id", "?"), msg.get("sender_name", "?"),
                        msg.get("text", ""))
        for pub in g.get("published", []):
            text = pub.get("text", "")
            repo.add_out(gid, None, "sent", "chat", [], text, text)
        for state in (g.get("security_states") or {}).values():
            until = state.get("filtered_until") or 0
            if until:
                repo.set_filtered(gid, state.get("user_id", "?"), until,
                                  state.get("status", "temp"))
    repo.flush_global_stats()
    backup = old.with_suffix(".json.bak")
    old.rename(backup)
    print(f"migrated {len(groups)} groups; old file -> {backup}")


if __name__ == "__main__":
    migrate()
