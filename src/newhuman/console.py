# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
"""Interactive console.

Read state, run a drill, manage blocklist and memos, edit prompts and runtime
parameters, all without a browser. Writes go through the same code paths as the
WebUI so behaviour cannot drift.
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
from pathlib import Path

from newhuman.app import App
from newhuman.settings import Settings, WRITABLE, resolve_env_file
from newhuman.store.prompt_store import PromptStore
from newhuman.version import VERSION_DISPLAY

PROMPTS = ["main", "post", "edit"]

MENU = [
    ("1", "status", "services, models, counters"),
    ("2", "groups", "list groups, pick current"),
    ("3", "bots", "registered bots, test credentials"),
    ("4", "health", "health checks"),
    ("5", "drill", "run one turn (never publishes)"),
    ("6", "memos", "list / approve / reject"),
    ("7", "security", "blocklist: list / block / unblock"),
    ("8", "prompt", "view or edit a prompt"),
    ("9", "params", "runtime parameters"),
    ("10", "talk", "edit persona in natural language"),
    ("11", "logs", "recent system log"),
    ("12", "providers", "list providers and models"),
    ("13", "memory", "probe / rebuild vector memory"),
    ("14", "ops", "version / health / settings"),
    ("15", "reset", "clear one/all overrides"),
    ("16", "restart", "restart both units"),
    ("17", "password", "change edit password (=>> .env)"),
    ("0", "quit", ""),
]


# ---------- helpers ----------

def _ask(label: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    try:
        value = input(f"  {label}{suffix}: ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return default
    return value or default


def _guard(app: App) -> bool:
    """Local console still asks for the edit password when one is configured."""
    pw = app.settings.edit_password
    if not pw:
        return True
    got = _ask("edit password")
    if got != pw:
        print("  wrong password")
        return False
    return True


def _pick_group(app: App) -> str:
    groups = app.repo.group_ids()
    if not groups:
        print("  no groups yet")
        return ""
    if len(groups) == 1:
        return groups[0]
    for i, gid in enumerate(groups, 1):
        print(f"  [{i}] {gid}")
    raw = _ask("pick", "1")
    try:
        return groups[int(raw) - 1]
    except (ValueError, IndexError):
        print("  invalid choice")
        return ""


def _table(rows: list[list[str]], widths: list[int]) -> None:
    for row in rows:
        cells = [str(c)[:w].ljust(w) for c, w in zip(row, widths)]
        print("  " + "  ".join(cells).rstrip())


# ---------- commands ----------

def cmd_status(app: App) -> None:
    s = app.settings
    rt = app.repo.runtime()
    print(f"  base url      {s.openai_base_url}")
    print(f"  main model    {s.main_model}  thinking={s.thinking_main}  max={s.max_tokens_main}")
    print(f"  post model    {s.post_model}  thinking={s.thinking_post}  max={s.max_tokens_post}")
    print(f"  edit model    {s.edit_model}  thinking={s.thinking_edit}  max={s.max_tokens_edit}")
    print(f"  debounce      {s.debounce_seconds}s")
    print(f"  data root     {s.data_root}")
    print(f"  first run     {rt.get('first_run_at', 0)}")
    print(f"  starts        {rt.get('starts', 0)}")
    total_in = total_out = 0
    groups = app.repo.group_ids()
    for gid in groups:
        c = app.repo.count_messages(gid)
        total_in += c["in_count"]
        total_out += c["out_count"]
    print(f"  sessions      {len(groups)}  messages {total_in} in / {total_out} out")
    for unit in ("newhuman-web", "newhuman-qq"):
        try:
            out = subprocess.run(["systemctl", "is-active", unit],
                                 capture_output=True, text=True, timeout=5)
            print(f"  {unit:<14}{out.stdout.strip() or 'unknown'}")
        except Exception:
            print(f"  {unit:<14}(systemd unavailable)")


def cmd_groups(app: App) -> None:
    groups = app.repo.group_ids()
    if not groups:
        print("  no groups; add the bot to a QQ group and @ it once")
        return
    rows = [["GROUP_ID", "IN", "OUT", "PROTOCOL", "NOTE"]]
    for gid in groups:
        counts = app.repo.count_messages(gid)
        meta = app.repo.group_meta(gid)
        rows.append([gid, counts["in_count"], counts["out_count"],
                     meta.get("protocol", ""), meta.get("note", "")])
    _table(rows, [36, 6, 6, 14, 20])


def cmd_bots(app: App) -> None:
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
        print(f"  {b['id']:<14} {b.get('protocol', ''):<14} "
              f"{b.get('app_id', ''):<14} {' '.join(flags)}")
    choice = _ask("test which bot id (blank = skip)")
    if choice:
        bot = next((b for b in bots if b["id"] == choice), None)
        if not bot:
            print("  unknown bot")
            return
        import httpx

        try:
            r = httpx.post(
                "https://bots.qq.com/app/getAppAccessToken",
                json={"appId": bot.get("app_id", ""),
                      "clientSecret": _secret_for(app, bot)},
                timeout=10,
            )
            data = r.json()
            if data.get("access_token"):
                print(f"  {choice}: ok, token valid {data.get('expires_in')}s")
            else:
                print(f"  {choice}: rejected — {data}")
        except Exception as e:  # noqa: BLE001
            print(f"  {choice}: request failed — {e}")


def _secret_for(app: App, bot: dict) -> str:
    from newhuman.store.repo import read_bot_secret

    return read_bot_secret(app.settings.data_root, bot)


def write_edit_password(path: Path, new: str) -> bool:
    """Set NEWHUMAN_EDIT_PASSWORD in a .env file atomically, mode 600.

    Returns False when the file cannot be read or written.
    """
    key = "NEWHUMAN_EDIT_PASSWORD"
    value = new.strip()
    if any(c in value for c in " #'\""):
        value = '"' + value.replace('"', '\\"') + '"'
    try:
        lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    except OSError:
        return False
    replaced = False
    out: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith(key + "=") or stripped.startswith("export " + key + "="):
            prefix = "export " if stripped.startswith("export ") else ""
            out.append(f"{prefix}{key}={value}")
            replaced = True
        else:
            out.append(line)
    if not replaced:
        out.append(f"{key}={value}")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text("\n".join(out) + "\n", encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except OSError:
        return False
    return True


def cmd_password(app: App) -> None:
    """Change NEWHUMAN_EDIT_PASSWORD in the .env file, then ask for a restart."""
    import getpass

    if not _guard(app):
        return
    new = getpass.getpass("  new edit password (empty to cancel): ").strip()
    if not new:
        print("  cancelled")
        return
    again = getpass.getpass("  repeat new password: ").strip()
    if new != again:
        print("  passwords do not match")
        return
    path = resolve_env_file()
    if not write_edit_password(path, new):
        print(f"  cannot write {path}")
        return
    app.settings.edit_password = new  # effective in this process
    print(f"  edit password updated in {path} (mode 600)")
    print("  restart the web service for running processes to pick it up.")


def cmd_health(app: App) -> None:
    s = app.settings
    from newhuman.providers import resolve_provider
    try:
        provider = resolve_provider(s.data_root, s, "default")
    except Exception:
        provider = {"api_key": ""}
    checks = [
        ("model credentials", bool(provider.get("api_key"))),
        ("edit password", bool(s.edit_password)),
        ("bots registered", len(__import__("newhuman.store.repo", fromlist=["load_bots"]).load_bots(s.data_root)) > 0),
        ("groups connected", len(app.repo.group_ids()) > 0),
    ]
    for name, ok in checks:
        print(f"  {name:<22} {'ok' if ok else 'missing'}")


def cmd_drill(app: App) -> None:
    gid = _pick_group(app)
    if not gid:
        return
    text = _ask("message")
    if not text:
        return
    result = asyncio.run(app.web_turn(gid, text, mode="chat"))
    print(json.dumps(result, ensure_ascii=False, indent=2))


def cmd_memos(app: App) -> None:
    from newhuman.store.repo import all_pending_memos

    memos = all_pending_memos(app.settings.data_root)
    if not memos:
        print("  no pending approvals")
        return
    for m in memos:
        print(f"  {m.get('bot_id', 'default'):<10} {m['group_id']:<36} {m['id']}  {m.get('reason', '')[:60]}")
    action = _ask("approve / reject / skip", "skip")
    if action not in {"approve", "reject"}:
        return
    if not _guard(app):
        return
    memo_id = _ask("memo id")
    target = next((m for m in memos if m["id"] == memo_id), None)
    if not target:
        print("  no such pending memo")
        return
    target_app = app if target.get("bot_id", app.bot_id) == app.bot_id else App(app.settings, bot_id=target.get("bot_id", "default"))
    gid = target["group_id"]
    if action == "approve":
        text = _ask("text to write into persona", "（未填写）")
        if target_app.approve_memo(gid, memo_id, text):
            print("  approved")
        else:
            print("  approve failed: memo is gone or already resolved")
    else:
        if target_app.reject_memo(gid, memo_id):
            print("  rejected")
        else:
            print("  reject failed: memo is gone or already resolved")


def cmd_security(app: App) -> None:
    gid = _pick_group(app)
    if not gid:
        return
    state = app.repo.security(gid)
    filtered = state.get("filtered", [])
    if not filtered:
        print("  no accounts restricted")
    else:
        import time as _t

        now = _t.time()
        for item in filtered:
            until = item.get("until") or 0
            left = max(0, int(until - now))
            print(f"  {item.get('sender_id', ''):<36} {item.get('level', ''):<10} "
                  f"{'permanent' if not until else f'{left}s left'}")
    action = _ask("block / unblock / skip", "skip")
    if action in {"block", "unblock"} and not _guard(app):
        return
    if action == "block":
        sender = _ask("sender id")
        level = _ask("level (permanent / 1h / 6h / 24h)", "permanent")
        import time as _t

        seconds = {"1h": 3600, "6h": 21600, "24h": 86400}.get(level, 0)
        until = _t.time() + seconds if seconds else 10 ** 13
        app.repo.set_filtered(gid, sender, until, "permanent" if not seconds else "temp")
        print("  blocked")
    elif action == "unblock":
        sender = _ask("sender id")
        app.repo.set_filtered(gid, sender, None, "manual")
        print("  unblocked")


def cmd_prompt(app: App) -> None:
    store = PromptStore(app.settings.prompt_dir)
    name = _ask("prompt (main / post / edit)", "post")
    if name not in PROMPTS:
        print("  unknown prompt")
        return
    from newhuman.context import EDIT_SYSTEM, MAIN_SYSTEM, POST_SYSTEM

    defaults = {"main": MAIN_SYSTEM, "post": POST_SYSTEM, "edit": EDIT_SYSTEM}
    current = store.get(f"{name}.txt", defaults[name])
    print(f"\n--- {name} ({len(current)} chars) ---")
    print(current)
    print("--- end ---")
    action = _ask("edit / reset / skip", "skip")
    if action == "edit":
        if not _guard(app):
            return
        print("  paste new text, end with a single line containing .")
        lines = []
        while True:
            try:
                line = input()
            except (EOFError, KeyboardInterrupt):
                break
            if line.strip() == ".":
                break
            lines.append(line)
        text = "\n".join(lines).strip()
        if not text:
            print("  empty prompt ignored")
            return
        store.set(f"{name}.txt", text)
        print("  saved; next generation uses it")
    elif action == "reset":
        if not _guard(app):
            return
        store.reset(f"{name}.txt")
        print("  restored default")


def cmd_params(app: App) -> None:
    s = app.settings
    print("  current values:")
    for key in sorted(WRITABLE):
        print(f"    {key:<24}{getattr(s, key, '')}")
    edits = _ask("set key=value pairs (comma separated, blank = skip)")
    if not edits:
        return
    if not _guard(app):
        return
    values: dict = {}
    for pair in edits.split(","):
        if "=" not in pair:
            continue
        key, _, raw = pair.partition("=")
        key, raw = key.strip(), raw.strip()
        if key not in WRITABLE:
            print(f"  skipped unknown key {key}")
            continue
        try:
            current = getattr(s, key)
            if isinstance(current, bool):
                values[key] = raw.strip().lower() in {"1", "true", "yes", "on"}
            elif isinstance(current, (int, float)):
                values[key] = type(current)(raw)
            else:
                values[key] = raw
        except Exception:
            print(f"  skipped {key}: invalid value {raw!r}")
            continue
    written = s.write_overrides(values)
    print(f"  written: {written}")


def cmd_talk(app: App) -> None:
    gid = _pick_group(app)
    if not gid:
        return
    if not _guard(app):
        return
    text = _ask("what to tell the persona")
    if not text:
        return
    result = asyncio.run(app.web_turn(gid, text, mode="edit"))
    print(f"  persona replied: {str(result.get('reply', result))[:200]}")


def cmd_logs(app: App) -> None:
    unit = _ask("unit (web / qq)", "web")
    unit = "newhuman-qq" if unit == "qq" else "newhuman-web"
    lines = _ask("lines", "30")
    try:
        out = subprocess.run(
            ["journalctl", "-u", unit, "-n", lines, "--no-pager"],
            capture_output=True, text=True, timeout=15,
        )
        print(out.stdout[-4000:])
    except Exception as e:  # noqa: BLE001
        print(f"  failed: {e}")


def cmd_restart() -> None:
    for unit in ("newhuman-web", "newhuman-qq"):
        try:
            subprocess.run(["systemctl", "restart", unit], check=True, timeout=30)
            print(f"  restarted {unit}")
        except Exception as e:  # noqa: BLE001
            print(f"  {unit}: {e}")




def cmd_providers(app: App) -> None:
    from newhuman.providers import load_providers
    ps = load_providers(app.settings.data_root)
    print("  configured providers:")
    for p in ps:
        print(f"    {p.get('id',''):<12} {p.get('name',''):<16} {p.get('base_url','')}")
    print("  active routes:")
    for k in ("main_provider","post_provider","edit_provider","embed_provider"):
        print(f"    {k:<18}{getattr(app.settings,k,'')}")
    if _ask("refresh model list now? [y/N]") in {"y","yes"}:
        if not _guard(app):
            return
        from newhuman.providers import refresh_models
        r = refresh_models(app.settings.data_root, app.settings)
        print(f"  refreshed: {r}")


def cmd_memory(app: App) -> None:
    print("  memory is a rolling window; vector recall is an optional supplement")
    print(f"    mode: {app.settings.memory_mode}  embed: {app.settings.embed_model}")
    action = _ask("action: probe / rebuild / blank = skip", "probe")
    if action == "probe":
        from newhuman.llm.client import LLMClient
        from newhuman.store.repo import iter_bot_repos
        from newhuman.store.vectors import VectorStore
        vec = asyncio.run(LLMClient(app.settings).embed("ping"))
        print(f"    embed: {'ok' if vec else 'unavailable'} ({app.settings.embed_model})")
        if vec:
            for _bid, repo in iter_bot_repos(app.settings.data_root):
                for g in repo.groups():
                    gid = g.get("group_id", "")
                    st = VectorStore(repo.gdir(gid), gid)
                    print(f"    {gid}: {st.count()} vectors")
    elif action == "rebuild":
        print("    use web console /api/memory/rebuild for a full rebuild")


def cmd_ops(app: App) -> None:
    from newhuman.store.repo import load_bots
    from newhuman.version import VERSION_DISPLAY, COPYRIGHT
    print(f"  {VERSION_DISPLAY}")
    print(f"  {COPYRIGHT}")
    print(f"  api base: {app.settings.openai_base_url}")
    print(f"  data root: {app.settings.data_root}")
    print(f"  prompt dir: {app.settings.prompt_dir}")
    if _ask("run health check? [y/N]") in {"y","yes"}:
        print(f"    model: {app.settings.main_model}")
        print(f"    edit password: {'set' if app.settings.edit_password else 'not set'}")
        print(f"    bots: {len(load_bots(app.settings.data_root))}")


def cmd_reset(app: App) -> None:
    if not _guard(app):
        return
    key = _ask("key to clear (blank = all)")
    if key:
        print(f"  cleared: {app.settings.clear_overrides([key])}")
    elif _ask("clear ALL overrides? type yes") == "yes":
        print(f"  cleared: {app.settings.clear_overrides(None)}")
    else:
        print("  nothing changed")


HANDLERS = {
    "1": cmd_status,
    "2": cmd_groups,
    "3": cmd_bots,
    "4": cmd_health,
    "5": cmd_drill,
    "6": cmd_memos,
    "7": cmd_security,
    "8": cmd_prompt,
    "9": cmd_params,
    "10": cmd_talk,
    "11": cmd_logs,
    "12": cmd_providers,
    "13": cmd_memory,
    "14": cmd_ops,
    "15": cmd_reset,
    "17": cmd_password,
}


def main() -> None:
    settings = Settings.from_env()
    app = App(settings)
    print(f"\n  {VERSION_DISPLAY} console")
    print("  number to run, q to quit\n")
    while True:
        for key, name, note in MENU:
            print(f"  [{key:>2}] {name:<8} {note}")
        try:
            choice = input("\n  > ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("\n  bye")
            return
        print()
        if choice in {"q", "quit", "exit", "0"}:
            print("  bye")
            return
        if choice == "16":
            cmd_restart()
        elif choice == "12":
            cmd_providers(app)
        elif choice == "13":
            cmd_memory(app)
        elif choice == "14":
            cmd_ops(app)
        elif choice == "15":
            cmd_reset(app)
        elif choice in HANDLERS:
            try:
                HANDLERS[choice](app)
            except Exception as e:  # noqa: BLE001
                print(f"  error: {e}")
        else:
            print("  unknown choice")
        print()


if __name__ == "__main__":
    main()
