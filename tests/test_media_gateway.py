from types import SimpleNamespace

from newhuman.providers import ensure_default_provider, public_provider, resolve_provider
from newhuman.runtime.gateway import chunk_ranges
from newhuman.runtime.media import normalize
from newhuman.store.repo import read_bot_secret, write_bot_secret


def test_media_normalize_image():
    m = normalize("", "https://example.com/a.jpg", "a.jpg", "", 10)
    assert m["kind"] == "image"
    assert m["mime"] == "image/jpeg"


def test_chunk_ranges_cover_file():
    parts = chunk_ranges(9 * 1024 * 1024, 4 * 1024 * 1024)
    assert parts[0] == (0, 4 * 1024 * 1024)
    assert parts[-1][1] == 9 * 1024 * 1024
    assert all(a < b for a, b in parts)


def test_default_provider_is_persisted(tmp_path):
    s = SimpleNamespace(openai_base_url="http://demo/v1", openai_api_key="secret")
    items = ensure_default_provider(tmp_path, s)
    assert items[0]["id"] == "default"
    assert resolve_provider(tmp_path, s, "default")["base_url"] == "http://demo/v1"
    assert "api_key" not in public_provider(items[0])


def test_bot_secret_has_no_env_fallback(tmp_path, monkeypatch):
    monkeypatch.setenv("QQ_APP_SECRET", "from-env")
    bot = {"id": "demo", "secret_env": "QQ_APP_SECRET"}
    assert read_bot_secret(tmp_path, bot) == ""
    write_bot_secret(tmp_path, "demo", "explicit")
    assert read_bot_secret(tmp_path, bot) == "explicit"


def test_collect_images_data_url():
    import asyncio
    from newhuman.runtime.media import collect_images
    rec = {"media": [{"kind": "image", "url": "data:image/png;base64,AAAA"}]}
    got = asyncio.run(collect_images([rec]))
    assert got and got[0].startswith("data:image/png;base64,")


def test_onebot_media_normalization():
    from types import SimpleNamespace
    from newhuman.runtime.gateway import Gateway
    ev = SimpleNamespace(message=[
        SimpleNamespace(type="image", data={"url": "https://example.com/a.png"}),
        SimpleNamespace(type="file", data={"name": "x.zip", "size": 123}),
    ])
    media = Gateway.onebot_media(ev)
    assert media[0]["kind"] == "image"
    assert media[1]["kind"] == "file"
    assert media[1]["filename"] == "x.zip"
