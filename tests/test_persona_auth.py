from __future__ import annotations

from newhuman.settings import Settings


def test_settings_from_env_defaults():
    s = Settings.from_env()
    assert s.main_model
    assert s.post_model
    assert s.edit_model
    assert s.data_root


def test_settings_custom_values():
    s = Settings(main_model="a", post_model="b", edit_model="c", edit_password="pw")
    assert (s.main_model, s.post_model, s.edit_model) == ("a", "b", "c")
    assert s.edit_password == "pw"
