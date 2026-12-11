# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
"""Command line surface.

Human output goes to stdout; diagnostics and errors go to stderr. Every
listing command also accepts --json so scripts never parse tables.
"""
from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from pathlib import Path

import typer

from newhuman.app import App
from newhuman.service_logging import setup_logging
from newhuman.settings import WRITABLE, Settings

cli = typer.Typer(add_completion=False, no_args_is_help=True)


def _emit(data, as_json: bool) -> None:
    if as_json:
        typer.echo(json.dumps(data, ensure_ascii=False, indent=2))
        return
    for key, value in data.items():
        typer.echo(f"{key}={value}")


def _fail(message: str, code: int = 1) -> None:
    typer.echo(f"error: {message}", err=True)
    raise typer.Exit(code)


@cli.callback(invoke_without_command=True)
def _root(version: bool = typer.Option(False, "--version", help="print version and exit")):
    setup_logging()
    if version:
        from newhuman.version import VERSION_DISPLAY
        typer.echo(VERSION_DISPLAY)
        raise typer.Exit(0)


@cli.command()
def serve(host: str = typer.Option("", help="listen address"), port: int = typer.Option(0, help="listen port")):
    """run the admin web service."""
    import uvicorn

    s = Settings.from_env()
    uvicorn.run("newhuman.web_server:app", host=host or s.web_host, port=port or s.web_port)


@cli.command()
def chat(group_id: str = "local", text: str = "你好", mode: str = "chat",
         as_json: bool = typer.Option(False, "--json")):
    """run one turn from the terminal; never publishes."""
    app = App(Settings.from_env())
    result = asyncio.run(app.web_turn(group_id, text, mode=mode))
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@cli.command()
def status(as_json: bool = typer.Option(False, "--json")):
    """show counters and health summary."""
    app = App(Settings.from_env())
    stats = app.repo.flush_global_stats()
    data = {
        "version": __import__("newhuman.version", fromlist=["__version__"]).__version__,
        "sessions": len(app.repo.groups()),
        "messages_in": stats.get("in_count", 0),
        "messages_out": stats.get("out_count", 0),
    }
    _emit(data, as_json)


@cli.command("sessions")
def sessions(bot: str = typer.Option("default", "--bot"), as_json: bool = typer.Option(False, "--json")):
    """list sessions (group and private)."""
    app = App(Settings.from_env(), bot_id=bot)
    rows = app.repo.groups()
    if as_json:
        typer.echo(json.dumps(rows, ensure_ascii=False, indent=2))
        return
    if not rows:
        typer.echo("no sessions", err=True)
        return
    for row in rows:
        typer.echo(
            f"{row.get('session_id') or row.get('group_id')}\t"
            f"{row.get('kind', 'group')}\t{row.get('note') or '-'}\t"
            f"in={row.get('in_count', 0)} out={row.get('out_count', 0)}"
        )


@cli.command()
def providers(as_json: bool = typer.Option(False, "--json")):
    """list configured AI providers (keys redacted)."""
    from newhuman.providers import ensure_default_provider, public_provider

    s = Settings.from_env()
    rows = [public_provider(p) for p in ensure_default_provider(s.data_root, s)]
    if as_json:
        typer.echo(json.dumps(rows, ensure_ascii=False, indent=2))
        return
    for r in rows:
        typer.echo(f"{r['id']}\t{r.get('base_url') or '-'}\t"
                   f"key={'yes' if r.get('has_api_key') else 'no'}\t"
                   f"{'builtin' if r.get('builtin') else 'user'}")


@cli.command("config")
def config_get(key: str = typer.Argument(""), as_json: bool = typer.Option(False, "--json")):
    """read effective settings; no key prints the full map."""
    s = Settings.from_env()
    if key:
        if key not in WRITABLE:
            _fail(f"unknown key {key}", 2)
        value = getattr(s, key, None)
        if any(x in key for x in ("key", "secret", "password")):
            value = "***" if value else ""
        typer.echo(json.dumps({key: value}, ensure_ascii=False))
        return
    data = {}
    for k in sorted(WRITABLE):
        value = getattr(s, k, None)
        if any(x in k for x in ("key", "secret", "password")):
            value = "***" if value else ""
        data[k] = value
    if as_json:
        typer.echo(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        for k, v in data.items():
            typer.echo(f"{k}={v}")


@cli.command("set")
def config_set(pair: str = typer.Argument(..., help="key=value"), force: bool = typer.Option(False, "--force")):
    """persist one runtime setting to overrides.json."""
    if "=" not in pair:
        _fail("expected key=value", 2)
    key, _, raw = pair.partition("=")
    key, raw = key.strip(), raw.strip()
    if key not in WRITABLE:
        _fail(f"unknown key {key}", 2)
    s = Settings.from_env()
    if s.edit_password and not force:
        _fail("setting writes require --force in non-interactive mode", 3)
    current = getattr(s, key, "")
    if isinstance(current, bool):
        value = raw.lower() in {"1", "true", "yes", "on"}
    elif isinstance(current, (int, float)):
        value = type(current)(raw)
    else:
        value = raw
    written = s.write_overrides({key: value})
    typer.echo(f"written={json.dumps(written, ensure_ascii=False)}")


@cli.command("v2")
def v2(action: str = typer.Argument("health"), bot_id: str = typer.Argument(""), session_id: str = typer.Argument(""), text: str = typer.Option("", "--text")):
    """v2 backend: health|sessions|messages|persona|migrate."""
    from newhuman.core.service import Backend, migrate_legacy

    s = Settings.from_env()
    backend = Backend(s)
    if action == "health":
        _emit(backend.diagnostics(), False)
        return
    if action == "sessions":
        _emit({"sessions": backend.store.sessions(bot_id)}, False)
        return
    if action == "messages" and bot_id and session_id:
        _emit({"messages": backend.history(bot_id, session_id)}, False)
        return
    if action == "persona" and bot_id and session_id:
        if text:
            _emit({"persona": backend.set_persona(bot_id, session_id, text)}, False)
        else:
            _emit({"persona": backend.persona(bot_id, session_id)}, False)
        return
    if action == "migrate":
        _emit(migrate_legacy(s), False)
        return
    _fail("usage: v2 health|sessions [bot]|messages <bot> <session>|persona <bot> <session> [--text ...]|migrate", 2)

@cli.command("infra")
def infra(action: str = typer.Argument("stats")):
    """inspect or backfill the SQLite telemetry index."""
    from newhuman.infra.db import record_message, record_turn, stats
    from newhuman.store.repo import iter_bot_repos

    s = Settings.from_env()
    if action == "stats":
        typer.echo(json.dumps(stats(s.data_root), ensure_ascii=False, indent=2))
        return
    if action != "backfill":
        _fail("usage: infra stats|backfill", 2)
    msgs = turns = 0
    for bot_id, repo in iter_bot_repos(s.data_root):
        for gid in repo.group_ids():
            for rec in repo.messages(gid, 100000):
                record_message(s.data_root, bot_id, gid, rec)
                msgs += 1
            for path in sorted(repo.gdir(gid).glob("debug-*.json")):
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                except Exception:
                    continue
                for turn in data.get("turns", []):
                    record_turn(s.data_root, bot_id, gid, turn)
                    turns += 1
    typer.echo(json.dumps({"messages": msgs, "turns": turns}, ensure_ascii=False))

@cli.command("profile")
def profile_cmd(action: str = typer.Argument("list"), pid: str = typer.Argument(""), values: str = typer.Option("", "--set", help="key=value,key=value")):
    """list/use/save/delete custom configuration profiles."""
    s = Settings.from_env()
    data = s.load_profiles()
    if action == "list":
        _emit({"active": data.get("active"), "profiles": sorted(data.get("profiles", {}))}, False)
        return
    if action == "use" and pid:
        try:
            result = s.apply_profile(pid)
        except KeyError:
            _fail("unknown profile", 2)
        typer.echo(json.dumps(result, ensure_ascii=False))
        return
    if action == "save" and pid:
        payload: dict = {}
        for pair in [x for x in values.split(",") if x]:
            if "=" not in pair:
                _fail("expected key=value", 2)
            k, _, v = pair.partition("=")
            payload[k.strip()] = v.strip()
        data["profiles"][pid] = payload
        s.save_profiles(data)
        typer.echo(f"saved={pid}")
        return
    if action == "delete" and pid:
        if pid == "default":
            _fail("default profile cannot be deleted", 2)
        data["profiles"].pop(pid, None)
        if data.get("active") == pid:
            data["active"] = "default"
        s.save_profiles(data)
        typer.echo(f"deleted={pid}")
        return
    _fail("usage: profile list|use <id>|save <id> --set k=v|delete <id>", 2)

@cli.command()
def memory(as_json: bool = typer.Option(False, "--json")):
    """report whether embedding search is usable."""
    s = Settings.from_env()
    from newhuman.llm.client import LLMClient

    vec = asyncio.run(LLMClient(s).embed("ping"))
    data = {"model": s.embed_model, "ok": bool(vec), "dim": len(vec) if vec else 0}
    _emit(data, as_json)


@cli.command()
def logs(unit: str = typer.Option("newhuman-web", "--unit"),
         lines: int = typer.Option(100, "--lines"),
         level: str = typer.Option("", "--level"),
         query: str = typer.Option("", "--query")):
    """read the systemd journal for a NewHuman unit."""
    if unit not in ("newhuman-web", "newhuman-qq"):
        _fail("unit must be newhuman-web or newhuman-qq", 2)
    cmd = ["journalctl", "-u", unit, "-n", str(max(1, min(lines, 2000))), "--no-pager", "-o", "short-iso"]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=15).stdout
    except Exception as exc:
        _fail(f"journalctl failed: {exc}", 1)
    for line in out.splitlines():
        if query and query.lower() not in line.lower():
            continue
        if level == "error" and not any(k in line.lower() for k in ("error", "fatal", "traceback", "failed")):
            continue
        if level == "warn" and not any(k in line.lower() for k in ("warn", "error", "fatal", "traceback")):
            continue
        typer.echo(line)


@cli.command()
def restart(unit: str = typer.Option("newhuman-web", "--unit")):
    """restart one managed systemd unit."""
    if unit not in ("newhuman-web", "newhuman-qq"):
        _fail("unit must be newhuman-web or newhuman-qq", 2)
    try:
        subprocess.run(["systemctl", "restart", unit], check=True, timeout=25)
    except Exception as exc:
        _fail(f"restart failed: {exc}", 1)
    typer.echo(f"restarted={unit}")


@cli.command()
def memo(group_id: str, memo_id: str, approve: bool = True, text: str = ""):
    """approve or reject one memo."""
    app = App(Settings.from_env())
    result = app.approve_memo(group_id, memo_id, text or "（未填写）") if approve else app.reject_memo(group_id, memo_id)
    typer.echo(json.dumps(result or {}, ensure_ascii=False, indent=2))


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
