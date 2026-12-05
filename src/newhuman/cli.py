from __future__ import annotations

import typer
from newhuman.app import App
from newhuman.logging import setup_logging
from newhuman.settings import Settings

app = typer.Typer()


@app.command()
def local(
    text: str = "你好",
    group_id: str = "local",
    sender: str = "operator",
):
    setup_logging()
    settings = Settings.from_env()
    application = App(settings)
    result = application.handle_text(text, group_id=group_id, sender_id=sender)
    typer.echo(result.model_dump_json(ensure_ascii=False, indent=2) if hasattr(result, "model_dump_json") else str(result))


@app.command()
def web():
    import uvicorn

    uvicorn.run("newhuman.web_server:app", host="0.0.0.0", port=8765)


@app.command()
def check():
    typer.echo("newhuman ok")


if __name__ == "__main__":
    app()
