from __future__ import annotations

import typer
from newhuman.app import App
from newhuman.logging import setup_logging
from newhuman.runtime.router import Router
from newhuman.settings import Settings

app = typer.Typer()


@app.command()
def local(
    group_id: str = "test-group",
    sender: str = "tester",
    text: str = "你好",
    api_key: str = "",
    base_url: str = "https://api.openai.com/v1",
):
    setup_logging()
    settings = Settings(openai_api_key=api_key, openai_base_url=base_url)
    application = App(settings)
    event = Router().parse(text, group_id, sender)
    result = application.handle_event(event)
    typer.echo(result.model_dump_json() if result else "no result")


@app.command()
def check():
    typer.echo("newhuman skeleton ok")


if __name__ == "__main__":
    app()
