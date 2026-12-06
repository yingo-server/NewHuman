# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
"""Interactive console. Read-only inspection plus a few safe actions.

Everything that mutates configuration lives in the WebUI; this menu exists so
an operator on a terminal can see state and run a drill without a browser.
"""
from __future__ import annotations

import asyncio
import json
import subprocess

from newhuman.app import App
from newhuman.settings import Settings
from newhuman.version import VERSION_DISPLAY

MENU = [
    ("1", "status", "services, models, groups"),
    ("2", "groups", "list groups with counters"),
    ("3", "bots", "registered bots"),
    ("4", "health", "health checks"),
    ("5", "drill", "run one chat turn, never publishes"),
    ("6", "memos", "pending approvals"),
    ("7", "restart", "restart both systemd units"),
    ("0", "quit", ""),
]


def _row(key: str, name: str, note: str) -> str:
    return f"  [{key}] {name:<8} {note}"


def _show_status(app: App) -> None:
    s = app.settings
    print("  base url     ", s.openai_base_url)
    print("  main model   ", s.main_model, f"thinking={s.thinking_main}")
    print("  post model   ", s.post_model, f"thinking={s.thinking_post}")
    print("  edit model   ", s.edit_model, f"thinking={s.thinking_edit}")
    print("  debounce     ", f"{s.debounce_seconds}s")
    print("  data root    ", s.data_root)
    for unit in ("newhuman-web", "newhuman-qq"):
        try:
            out = subprocess.run(
                ["systemctl", "is-active", unit],
                capture_output=True, text=True, timeout=5,
            )
            print(f"  {unit:<14}", out.stdout.strip() or "unknown")
        except Exception:
            print(f"  {unit:<14}", "(systemd unavailable)")


def _show_groups(app: App) -> None:
    groups = app.repo.groups()
    if not groups:
        print("  no groups yet; add the bot to a QQ group and @ it once")
        return
    for g in groups:
        counts = app.repo.count_messages(g["group_id"])
        print(
            f"  {g['group_id']:<36} in={counts['in_count']:<5} out={counts['out_count']:<5}"
            f" {g.get('protocol', '')}"
        )


def _show_bots(app: App) -> None:
    from newhuman.store.repo import load_bots

    bots = load_bots(app.settings.data_root)
    if not bots:
        print("  no bots registered")
        return
    for b in bots:
        flags = []
        if b.get("active_message"):
            flags.append("active-message")
        if not b.get("enabled", True):
            flags.append("disabled")
        print(f"  {b['id']:<14} {b.get('protocol', ''):<14} {b.get('app_id', ''):<14} {' '.join(flags)}")


def _show_health(app: App) -> None:
    s = app.settings
    checks = {
        "model credentials": bool(s.openai_api_key),
        "edit password": bool(s.edit_password),
    }
    for name, ok in checks.items():
        print(f"  {name:<20} {'ok' if ok else 'missing'}")


def _show_memos(app: App) -> None:
    memos = app.repo.all_pending_memos()
    if not memos:
        print("  no pending approvals")
        return
    for m in memos:
        print(f"  {m['group_id']:<36} {m['id']}  {m.get('problem', '')[:60]}")


def _drill(app: App) -> None:
    group = input("  group id (blank = first): ").strip()
    if not group:
        groups = app.repo.groups()
        if not groups:
            print("  no groups")
            return
        group = groups[0]["group_id"]
    text = input("  message: ").strip()
    if not text:
        return
    result = asyncio.run(app.web_turn(group, text, mode="chat"))
    print(json.dumps(result, ensure_ascii=False, indent=2))


def _restart() -> None:
    for unit in ("newhuman-web", "newhuman-qq"):
        try:
            subprocess.run(["systemctl", "restart", unit], check=False, timeout=30)
            print(f"  restarted {unit}")
        except Exception as e:  # noqa: BLE001
            print(f"  {unit}: {e}")


def main() -> None:
    settings = Settings.from_env()
    app = App(settings)
    print(f"\n  {VERSION_DISPLAY} console")
    print("  type a number, or q to quit\n")
    while True:
        for key, name, note in MENU:
            print(_row(key, name, note))
        choice = input("\n  > ").strip().lower()
        print()
        if choice in {"q", "quit", "exit", "0"}:
            print("  bye")
            return
        if choice == "1":
            _show_status(app)
        elif choice == "2":
            _show_groups(app)
        elif choice == "3":
            _show_bots(app)
        elif choice == "4":
            _show_health(app)
        elif choice == "5":
            _drill(app)
        elif choice == "6":
            _show_memos(app)
        elif choice == "7":
            _restart()
        else:
            print("  unknown choice")
        print()


if __name__ == "__main__":
    main()
