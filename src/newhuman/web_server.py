from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import FileResponse

from newhuman.app import App
from newhuman.settings import Settings
from newhuman.web_admin import WebAdmin

app = FastAPI(title="NewHuman Admin")
settings = Settings.from_env()
application = App(settings)
admin = WebAdmin(application.repository, application.security, settings, application)


@app.get("/api/overview")
def overview():
    return admin.overview()


@app.get("/api/group/{group_id}")
def group(group_id: str):
    return admin.group(group_id)


@app.post("/api/unblock")
def unblock(group_id: str, user_id: str):
    return {"ok": admin.unblock(group_id, user_id)}


@app.post("/api/simulate")
def simulate(group_id: str, text: str, sender_id: str = "web-admin"):
    return admin.simulate(text, group_id, sender_id)


@app.post("/api/turn")
def turn(group_id: str, text: str, mode: str = "chat"):
    return admin.turn(text, group_id, mode=mode)


@app.post("/api/group/create")
def create_group(group_id: str):
    return admin.create_group(group_id)


@app.get("/")
def index():
    return FileResponse("web/index.html")
