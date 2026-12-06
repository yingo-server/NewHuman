# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
from __future__ import annotations

import asyncio
import json

from newhuman.app import App
from newhuman.settings import Settings
from newhuman.version import VERSION_DISPLAY

BANNER = r"""
  _   _                _   _                       _
 | \ | | _____      __| | | |_   _ _ __ ___   __ _| |
 |  \| |/ _ \ \ /\ / /| |_| | | | | '_ ` _ \ / _` | |
 | |\  |  __/\ V  V / |  _  | |_| | | | | | | (_| | |
 |_| \_|\___| \_/\_/  |_| |_|\__,_|_| |_| |_|\__,_|_|
"""


def ask(prompt: str, default: str = "") -> str:
    try:
        value = input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        return ""
    return value or default


class Console:
    def __init__(self):
        self.settings = Settings.from_env()
        self.app = App(self.settings)

    def status(self):
        stats = self.app.repo.flush_global_stats()
        usage = stats.get("usage", {})
        print("\n  概览")
        print(f"    群聊        {len(self.app.repo.groups())}")
        print(f"    今日收/发    {stats.get('in_count', 0)} / {stats.get('out_count', 0)}")
        print(f"    输入 tokens  {usage.get('input_tokens', 0)}")
        print(f"    输出 tokens  {usage.get('output_tokens', 0)}")
        print(f"    待处理备忘   {len(self.app.repo.all_pending_memos())}")

    def groups(self):
        items = self.app.repo.groups()
        print("\n  群聊")
        if not items:
            print("    （空）")
        for g in items:
            print(f"    {g['group_id']}  {g.get('note') or '-'}  in={g.get('in_count')} out={g.get('out_count')}")

    def test(self):
        gid = ask("  群 ID（回车用 default）: ", "default")
        mode = ask("  模式 chat/edit（回车 chat）: ", "chat")
        text = ask("  内容: ")
        if not text:
            return
        result = asyncio.run(self.app.web_turn(gid, text, mode=mode))
        print("\n  " + json.dumps(result, ensure_ascii=False, indent=2))

    def memos(self):
        items = self.app.repo.all_pending_memos()
        print("\n  待处理备忘")
        if not items:
            print("    （空）")
            return
        for m in items:
            print(f"    [{m['id']}] {m.get('group_note') or m['group_id']}  {m['category']}  {m['reason']}")
            print(f"      建议: {m['suggested']}")
        memo_id = ask("  要处理的 ID（回车跳过）: ")
        if not memo_id:
            return
        gid = ask("  群 ID: ")
        action = ask("  a=通过  r=驳回（回车 a）: ", "a")
        if action.lower().startswith("r"):
            self.app.reject_memo(gid, memo_id)
            print("  已驳回")
        else:
            text = ask("  写入主对话的内容（回车用原建议）: ")
            self.app.approve_memo(gid, memo_id, text or "（采纳备忘建议）")
            print("  已写入")

    def run(self):
        print(BANNER)
        print(f"  {VERSION_DISPLAY} console  ·  /help 见机器人命令")
        while True:
            print("\n  [1] 概览  [2] 群聊  [3] 演练  [4] 备忘  [5] 打开 WebUI  [0] 退出")
            choice = ask("  > ")
            if choice in ("0", "q", ""):
                break
            if choice == "1":
                self.status()
            elif choice == "2":
                self.groups()
            elif choice == "3":
                self.test()
            elif choice == "4":
                self.memos()
            elif choice == "5":
                print(f"  http://127.0.0.1:{self.settings.web_port}")


def main() -> None:
    Console().run()


if __name__ == "__main__":
    main()
