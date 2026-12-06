from __future__ import annotations

from newhuman.llm.sanitize import has_reasoning_leak, strip_reasoning
from newhuman.llm.openai_client import OpenAIClient
from newhuman.settings import Settings


def test_strip_think_block():
    raw = "<think\nplan stuff\n</think>你好啊"
    assert strip_reasoning(raw) == "你好啊"


def test_strip_reasoning_prefix():
    raw = "Thinking Process:\n\n1. **Analyze the Input:**\n   * user said hi\n\n你好"
    out = strip_reasoning(raw)
    assert "Thinking Process" not in out
    assert "Analyze the Input" not in out


def test_strip_final_marker():
    raw = "some reasoning\n\nFinal Answer: 就这样"
    assert strip_reasoning(raw) == "就这样"


def test_strip_keeps_clean_text():
    assert strip_reasoning("累成这样还上班") == "累成这样还上班"


def test_strip_empty():
    assert strip_reasoning("") == ""
    assert strip_reasoning("<thinkonly") == ""


def test_has_reasoning_leak():
    assert has_reasoning_leak("<think>x</think>y")
    assert has_reasoning_leak("Thinking Process: x")
    assert not has_reasoning_leak("累成这样还上班")


def test_thinking_kwargs_off():
    kw = OpenAIClient._thinking_kwargs("off")
    body = kw["extra_body"]
    assert body["thinking"]["type"] == "disabled"
    assert body["reasoning_effort"] == "none"


def test_thinking_kwargs_effort():
    kw = OpenAIClient._thinking_kwargs("high")
    body = kw["extra_body"]
    assert body["thinking"]["type"] == "enabled"
    assert body["reasoning_effort"] == "high"


def test_thinking_kwargs_invalid_defaults_off():
    kw = OpenAIClient._thinking_kwargs("garbage")
    assert kw["extra_body"]["thinking"]["type"] == "disabled"


def test_fallback_chain_order():
    settings = Settings(
        openai_api_key="x",
        main_model="a",
        model_fallbacks="b,c",
    )
    client = OpenAIClient(settings)
    assert client._chain("a") == ["a", "b", "c"]
