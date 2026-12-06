# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
from __future__ import annotations

import asyncio
import json

from newhuman.app import App
from newhuman.settings import Settings
from newhuman.version import LICENSE_ID, VERSION_DISPLAY


def ask(prompt: str, default: str = "") -> str:
    try:
        value = input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        return ""
    return value or default


def row(label: str, value: object, width: int = 14) -> str:
    return f"  {label.ljust(width)}{value}"


class Console:
    def __init__(self) -> None:
        self.settings = Settings.from_env()
        self.app = App(self.settings)

    def status(self) -> None:
        stats = self.app.repo.flush_global_stats()
        usage = stats.get("usage", {})
        groups = self.app.repo.groups()
        print()
        print(row("day", stats.get("day", "-")))
        print(row("groups", len(groups)))
        print(row("messages.in", stats.get("in_count", 0)))
        print(row("messages.out", stats.get("out_count", 0)))
        print(row("tokens.in", usage.get("input_tokens", 0)))
        print(row("tokens.out", usage.get("output_tokens", 0)))
        print(row("memos.pending", len(self.app.repo.all_pending_memos())))

    def groups(self) -> None:
        items = self.app.repo.groups()
        print()
        if not items:
            print("  no groups")
            return
        print(f"  {'GROUP_ID'.ljust(34)}{'IN'.rjust(6)}{'OUT'.rjust(6)}  NOTE")
        for g in items:
            gid = g["group_id"][:32]
            print(
                f"  {gid.ljust(34)}{g.get('in_count', 0):>6}{g.get('out_count', 0):>6}  "
                f"{g.get('note') or '-'}"
            )

    def drill(self) -> None:
        gid = ask("  group_id [default]: ", "default")
        mode = ask("  mode chat|edit [chat]: ", "chat")
        if mode not in ("chat", "edit"):
            print("  error: mode must be chat or edit")
            return
        text = ask("  input: ")
        if not text:
            return
        result = asyncio.run(self.app.web_turn(gid, text, mode=mode))
        print()
        print(json.dumps(result, ensure_ascii=False, indent=2))

    def memos(self) -> None:
        items = self.app.repo.all_pending_memos()
        print()
        if not items:
            print("  no pending memos")
            return
        for m in items:
            print(f"  {m['id']}  {m['group_id'][:24]}  {m['category']}")
            print(f"    reason    {m['reason']}")
            print(f"    suggested {m['suggested']}")
        memo_id = ask("  memo_id (empty to skip): ")
        if not memo_id:
            return
        gid = ask("  group_id: ")
        action = ask("  action approve|reject [approve]: ", "approve")
        if action.startswith("r"):
            self.app.reject_memo(gid, memo_id)
            print("  rejected")
            return
        text = ask("  text to append (empty keeps suggestion): ")
        self.app.approve_memo(gid, memo_id, text or "（采纳备忘建议）")
        print("  appended to dialogue")

    def run(self) -> None:
        print(f"\n  {VERSION_DISPLAY}")
        print(f"  {LICENSE_ID}")
        print("  type a number, or q to quit\n")
        while True:
            print("  1 status    2 groups    3 drill    4 memos    5 webui    q quit")
            choice = ask("  > ")
            if choice in ("", "q", "0"):
                break
            if choice == "1":
                self.status()
            elif choice == "2":
                self.groups()
            elif choice == "3":
                self.drill()
            elif choice == "4":
                self.memos()
            elif choice == "5":
                print(f"  http://127.0.0.1:{self.settings.web_port}")
            else:
                print("  unknown option")


def main() -> None:
    Console().run()


if __name__ == "__main__":
    main()
