from __future__ import annotations

import typer
from newhuman.app import App
from newhuman.logging import setup_logging
from newhuman.settings import Settings

app = typer.Typer(add_completion=False)


@app.command()
def console():
    """Interactive console: configure everything, read logs, test, manage."""
    from newhuman.console import Console

    Console().run()


@app.command()
def local(
    text: str = "你好",
    group_id: str = "local",
    sender: str = "operator",
):
    """Run one chat_mode turn from the command line."""
    setup_logging()
    settings = Settings.from_env()
    application = App(settings)
    result = application.handle_text(text, group_id=group_id, sender_id=sender)
    if hasattr(result, "model_dump_json"):
        typer.echo(result.model_dump_json(ensure_ascii=False, indent=2))
    else:
        typer.echo(str(result))


@app.command()
def web(port: int = 8765, host: str = "0.0.0.0"):
    """Start the admin WebUI."""
    import uvicorn

    uvicorn.run("newhuman.web_server:app", host=host, port=port)


@app.command()
def log(group: str = "", channel: str = "", n: int = 40):
    """Print logs. Leave group empty for mixed view."""
    from newhuman.logbus import LogBus

    settings = Settings.from_env()
    bus = LogBus(settings.log_dir)
    for line in bus.tail(group_id=group or None, channel=channel or None, limit=n):
        typer.echo(line)


@app.command()
def check():
    typer.echo("newhuman ok")


if __name__ == "__main__":
    app()
