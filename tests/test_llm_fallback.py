from __future__ import annotations

from newhuman.llm.openai_client import OpenAIClient
from newhuman.settings import Settings


class RecordingOpenAI:
    def __init__(self, script):
        self.script = script
        self.calls = []

    def chat(self, model, system, user, temperature=0.8):
        self.calls.append(model)
        raise RuntimeError("boom")


def test_fallback_chain_order(monkeypatch):
    settings = Settings(
        openai_api_key="x",
        main_model="cn:deepseek-v4-pro",
        model_fallbacks="cn:deepseek-v4-flash, cn:hy4flash-free",
    )
    client = OpenAIClient(settings)
    assert client._chain("cn:deepseek-v4-pro") == [
        "cn:deepseek-v4-pro",
        "cn:deepseek-v4-flash",
        "cn:hy4flash-free",
    ]


def test_fallback_chain_dedupe():
    settings = Settings(main_model="a", model_fallbacks="a, b , b")
    client = OpenAIClient(settings)
    assert client._chain("a") == ["a", "b"]
