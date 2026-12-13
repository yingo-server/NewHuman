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
import urllib.error
import urllib.request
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

def _authorize_write(settings: Settings, password: str = "") -> None:
    """Guardrail for CLI writes when an edit password is configured.

    The secret is taken from ``--password`` or ``NEWHUMAN_CLI_PASSWORD`` only —
    never from ``NEWHUMAN_EDIT_PASSWORD`` itself, otherwise the check would
    always pass because settings loading already copied it into the environment.
    This is a guardrail against accidental writes, not a security boundary: a
    local shell can read .env anyway.
    """
    if not settings.edit_password:
        return
    import hmac
    import os
    provided = (password or os.getenv("NEWHUMAN_CLI_PASSWORD") or "").strip()
    if not provided:
        _fail("this write needs --password (or NEWHUMAN_CLI_PASSWORD)", 3)
    if not hmac.compare_digest(provided, settings.edit_password):
        _fail("edit password is wrong", 3)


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
    _emit(result, as_json)


@cli.command()
def status(as_json: bool = typer.Option(False, "--json")):
    """show counters and health summary."""
    from newhuman.store.repo import Repo

    settings = Settings.from_env()
    repo = Repo(settings.data_root, "default")
    stats = repo.flush_global_stats()
    data = {
        "version": __import__("newhuman.version", fromlist=["__version__"]).__version__,
        "sessions": len(repo.groups()),
        "messages_in": stats.get("in_count", 0),
        "messages_out": stats.get("out_count", 0),
    }
    _emit(data, as_json)


@cli.command("sessions")
def sessions(bot: str = typer.Option("default", "--bot"), as_json: bool = typer.Option(False, "--json")):
    """list sessions (group and private)."""
    from newhuman.store.repo import Repo

    rows = Repo(Settings.from_env().data_root, bot).groups()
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
def config_set(pair: str = typer.Argument(..., help="key=value"),
               force: bool = typer.Option(False, "--force"),
               password: str = typer.Option("", "--password", help="edit password for this write")):
    """persist one runtime setting to overrides.json."""
    if "=" not in pair:
        _fail("expected key=value", 2)
    key, _, raw = pair.partition("=")
    key, raw = key.strip(), raw.strip()
    if key not in WRITABLE:
        _fail(f"unknown key {key}", 2)
    s = Settings.from_env()
    _authorize_write(s, password)
    current = getattr(s, key, "")
    if isinstance(current, bool):
        value = raw.lower() in {"1", "true", "yes", "on"}
    elif isinstance(current, (int, float)):
        try:
            value = type(current)(raw)
        except ValueError:
            _fail(f"invalid value for {key}: {raw}", 2)
    else:
        value = raw
    written = s.write_overrides({key: value})
    typer.echo(f"written={json.dumps(written, ensure_ascii=False)}")


@cli.command("profile")
def profile_cmd(action: str = typer.Argument("list"), pid: str = typer.Argument(""), values: str = typer.Option("", "--set", help="key=value,key=value"),
                password: str = typer.Option("", "--password", help="edit password for this write")):
    """list/use/save/delete custom configuration profiles."""
    s = Settings.from_env()
    data = s.load_profiles()
    if action == "list":
        _emit({"active": data.get("active"), "profiles": sorted(data.get("profiles", {}))}, False)
        return
    if action in {"use", "save", "delete"}:
        _authorize_write(s, password)
    if action == "use" and pid:
        try:
            result = s.apply_profile(pid)
        except KeyError:
            _fail("unknown profile", 2)
        typer.echo(json.dumps(result, ensure_ascii=False))
        return
    if action == "save" and pid:
        if not values.strip():
            _fail("refusing to save an empty profile; pass --set key=value", 2)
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

@cli.command("infra")
def infra(action: str = typer.Argument("stats")):
    """inspect or backfill the SQLite telemetry index."""
    from newhuman.infra.db import record_message, record_turn, stats
    from newhuman.store.repo import iter_bot_repos

    s = Settings.from_env()
    if action == "stats":
        _emit(stats(s.data_root), False)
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
    _emit({"messages": msgs, "turns": turns}, False)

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
def memo(group_id: str, memo_id: str, approve: bool = True, text: str = "",
         password: str = typer.Option("", "--password", help="edit password for this write")):
    """approve or reject one memo."""
    s = Settings.from_env()
    _authorize_write(s, password)
    app = App(s)
    result = app.approve_memo(group_id, memo_id, text or "（未填写）") if approve else app.reject_memo(group_id, memo_id)
    typer.echo(json.dumps(result or {}, ensure_ascii=False, indent=2))


@cli.command()
def api(method: str = typer.Argument("GET"), path: str = typer.Argument("/api/health"), body: str = typer.Option("", "--body"), as_json: bool = typer.Option(False, "--json")):
    """call a local HTTP endpoint through the running web service."""
    settings = Settings.from_env()
    base = f"http://127.0.0.1:{settings.web_port}"
    url = base + path if path.startswith("/") else f"{base}/{path}"
    headers: dict[str, str] = {}
    if settings.edit_password:
        headers["X-Edit-Password"] = settings.edit_password
    if body:
        try:
            parsed_body = json.loads(body)
            headers["Content-Type"] = "application/json"
            data: bytes | None = json.dumps(parsed_body, ensure_ascii=False).encode()
        except json.JSONDecodeError:
            headers["Content-Type"] = "text/plain"
            data = body.encode()
    else:
        data = b"{}" if method.upper() in ("POST", "PUT", "DELETE") else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            status = resp.status
            text = resp.read().decode()
    except urllib.error.HTTPError as exc:
        status = exc.code
        text = exc.read().decode()
    except Exception as exc:
        _fail(f"api request failed: {exc}", 1)
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        payload = text
    if as_json:
        _emit({"status": status, "body": payload}, True)
    else:
        typer.echo(f"status={status}")
        if payload not in ("", None):
            typer.echo(json.dumps(payload, ensure_ascii=False, indent=2) if isinstance(payload, (dict, list)) else str(payload))
    if status >= 400:
        _fail(f"api returned HTTP {status}", 1)


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
