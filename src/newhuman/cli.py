# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
from __future__ import annotations

import asyncio
import json

import typer

from newhuman.app import App
from newhuman.settings import Settings

cli = typer.Typer(add_completion=False)


@cli.command()
def serve(host: str = "", port: int = 0):
    """Run the admin WebUI."""
    import uvicorn

    s = Settings.from_env()
    uvicorn.run("newhuman.web_server:app", host=host or s.web_host, port=port or s.web_port)


@cli.command()
def chat(group_id: str = "local", text: str = "你好", mode: str = "chat"):
    """Run one turn from the terminal (never publishes)."""
    app = App(Settings.from_env())
    result = asyncio.run(app.web_turn(group_id, text, mode=mode))
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@cli.command()
def status():
    app = App(Settings.from_env())
    stats = app.repo.flush_global_stats()
    typer.echo(json.dumps(stats, ensure_ascii=False, indent=2))


@cli.command()
def groups():
    app = App(Settings.from_env())
    for g in app.repo.groups():
        typer.echo(f"{g['group_id']}  {g.get('note') or '-'}  in={g.get('in_count')} out={g.get('out_count')}")


@cli.command()
def memo(group_id: str, memo_id: str, approve: bool = True, text: str = ""):
    app = App(Settings.from_env())
    if approve:
        result = app.approve_memo(group_id, memo_id, text or "（未填写）")
    else:
        result = app.reject_memo(group_id, memo_id)
    typer.echo(json.dumps(result or {}, ensure_ascii=False, indent=2))


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
