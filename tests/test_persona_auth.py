from __future__ import annotations

from newhuman.settings import Settings
from newhuman.app import App


def test_settings_from_env_defaults(monkeypatch):
    settings = Settings.from_env()
    assert settings.main_model
    assert settings.post_model
    assert settings.edit_model
    assert settings.state_path.endswith("state.json")


def test_app_routes_edit_password():
    settings = Settings(edit_password="pw", openai_api_key="EMPTY")
    app = App(settings, sender=object())
    result = app.handle_text("(sys_edit,passwd-wrong) hi", group_id="g", sender_id="u")
    assert result == "EDIT_REFUSED: bad password"
