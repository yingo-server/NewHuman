# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
"""HTTP end-to-end tests against the real FastAPI routes.

No network: FastAPI TestClient drives the ASGI app in-process with the fake LLM
from conftest, so every route is exercised through the same stack production
uses (middleware, auth, routers, repos).
"""
from __future__ import annotations

import importlib
import pytest

PW = "pw"  # data_root fixture sets NEWHUMAN_EDIT_PASSWORD=pw


@pytest.fixture()
def client(data_root, fake_llm):
    """Fresh ASGI app + state per test, with an isolated data root."""
    import importlib
    import newhuman.web.state as st
    # Reload routers so they bind to the fresh state module, then reload the
    # shell which imports those routers.
    importlib.reload(st)  # bind settings to the new data_root first
    for name in ("bots", "groups", "memos", "providers", "security", "settings", "ops"):
        mod = importlib.import_module(f"newhuman.web.routes.{name}")
        importlib.reload(mod)  # routers rebind get_app to the fresh state
    import newhuman.web_server as ws
    importlib.reload(ws)
    st.apps.clear()
    from fastapi.testclient import TestClient
    # No context manager: skip lifespan's background stats loop.
    return TestClient(ws.app)


def h():
    return {"X-Edit-Password": PW}


def test_health_and_version(client):
    assert client.get("/api/health", headers=h()).status_code == 200
    v = client.get("/api/version", headers=h()).json()
    assert "version" in v


def test_requires_password_for_writes(client):
    # settings write is guarded by middleware; no header -> 403
    r = client.post("/api/settings", json={"debounce_seconds": "1"})
    assert r.status_code == 403
    r2 = client.post("/api/settings", json={"debounce_seconds": "1"}, headers=h())
    assert r2.status_code == 200


def test_groups_and_messages_round_trip(client):
    assert client.get("/api/groups", headers=h()).status_code == 200
    # seed a group via the note endpoint (write path)
    r = client.post("/api/groups/default/g1/note?note=hello", headers=h())
    assert r.status_code == 200
    groups = client.get("/api/groups", headers=h()).json()["groups"]
    assert any(g["group_id"] == "g1" for g in groups)
    msgs = client.get("/api/groups/default/g1/messages?limit=10", headers=h()).json()
    assert msgs["records"] == [] and msgs["total"] == 0


def test_bot_crud(client):
    r = client.post("/api/bots", json={
        "id": "e2e_bot", "name": "E2E", "app_id": "123", "app_secret": "s",
    }, headers=h())
    assert r.status_code == 200 and r.json()["ok"]
    bots = client.get("/api/bots", headers=h()).json()["bots"]
    b = next(x for x in bots if x["id"] == "e2e_bot")
    assert b["name"] == "E2E" and "app_secret" not in b
    # toggle enabled
    assert client.post("/api/bots/e2e_bot/enabled?enabled=false", headers=h()).status_code == 200
    bots = client.get("/api/bots", headers=h()).json()["bots"]
    assert next(x for x in bots if x["id"] == "e2e_bot")["enabled"] is False
    # delete
    assert client.delete("/api/bots/e2e_bot", headers=h()).status_code == 200


def test_prompt_get_write_reset(client):
    r = client.get("/api/prompts/main", headers=h()).json()
    assert "text" in r
    assert client.post("/api/prompts/main", json={"text": "custom persona"}, headers=h()).status_code == 200
    assert client.get("/api/prompts/main", headers=h()).json()["text"] == "custom persona"
    assert client.post("/api/prompts/main/reset", headers=h()).status_code == 200
    assert client.get("/api/prompts/main", headers=h()).json()["text"] != "custom persona"


def test_settings_patch_and_reset(client):
    r = client.post("/api/settings", json={"debounce_seconds": "2"}, headers=h()).json()
    assert r.get("ok") or "applied" in r
    s = client.get("/api/settings", headers=h()).json()
    field = next(f for f in s["fields"] if f["key"] == "debounce_seconds")
    assert float(field["value"]) == 2.0
    assert client.delete("/api/settings/debounce_seconds", headers=h()).status_code == 200


def test_password_endpoint_is_cli_only(client):
    r = client.post("/api/settings/password", json={"password": "x"}, headers=h())
    assert r.status_code == 405
    assert "console" in r.text or "[17]" in r.text


def test_no_password_blocks_non_loopback_writes(client):
    """With no password configured, writes from a non-loopback client are refused.

    TestClient reports client host 'testclient', which is not loopback, so this
    exercises the default-install protection added to the middleware.
    """
    import newhuman.web.state as st
    st.settings.edit_password = ""
    try:
        r = client.post("/api/settings", json={"debounce_seconds": "1"})
        assert r.status_code == 403
        # ordinary public read still works
        assert client.get("/api/health").status_code == 200
    finally:
        st.settings.edit_password = PW


def test_config_import_rejects_invalid_settings(client):
    r = client.post("/api/config/import",
                    json={"settings": {"memory_mode": "garbage"}}, headers=h())
    assert r.status_code == 400
    # a valid enum still imports
    ok = client.post("/api/config/import",
                     json={"settings": {"memory_mode": "window"}}, headers=h())
    assert ok.status_code == 200


def test_providers_crud(client):
    r = client.post("/api/providers", json={
        "id": "e2e_prov", "name": "E2E", "base_url": "http://x/v1", "api_key": "k",
    }, headers=h())
    assert r.status_code == 200
    ps = client.get("/api/providers", headers=h()).json()["providers"]
    assert any(p["id"] == "e2e_prov" for p in ps)
    assert client.delete("/api/providers/e2e_prov", headers=h()).status_code == 200


def test_validate_rejects_fractional_int(client):
    r = client.post("/api/settings/validate",
                    json={"max_tokens_main": "16.5"}, headers=h())
    assert r.status_code == 200
    assert r.json()["ok"] is False


def test_model_registry_crud(client):
    r = client.post("/api/model-registry",
                    json={"model": "gpt-4o-mini", "provider": "default"}, headers=h())
    assert r.status_code == 200, r.text
    mid = r.json()["model"]["id"]
    models = client.get("/api/model-registry", headers=h()).json()["models"]
    assert any(m["id"] == mid for m in models)
    assert client.delete(f"/api/model-registry/{mid}", headers=h()).status_code == 200
    assert not any(m["id"] == mid for m in client.get("/api/model-registry", headers=h()).json()["models"])


def test_model_registry_rejects_unknown_provider(client):
    r = client.post("/api/model-registry",
                    json={"model": "x", "provider": "nope"}, headers=h())
    assert r.status_code == 400
