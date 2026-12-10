# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
"""Shared fixtures: an isolated data root and a fake LLM.

No test touches the network. Every call into LLMClient.chat/stream/embed is
answered by a scripted fake so behaviour is deterministic.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


@pytest.fixture()
def data_root(tmp_path, monkeypatch):
    """Point the whole app at a throwaway directory."""
    root = tmp_path / "data"
    root.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("NEWHUMAN_DATA_ROOT", str(root))
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("NEWHUMAN_EDIT_PASSWORD", "pw")
    monkeypatch.setenv("NEWHUMAN_MEMORY_MODE", "window")
    return root


class FakeLLM:
    """Scripted LLM client. Queue replies with `say()` / `judge()`."""

    def __init__(self) -> None:
        self.chat_replies: list[str] = []
        self.post_replies: list[str] = []
        self.embed_vector: list[float] | None = [1.0, 0.0, 0.0]
        self.calls: list[dict] = []

    def say(self, text: str) -> "FakeLLM":
        self.chat_replies.append(text)
        return self

    def judge(self, verdict: str) -> "FakeLLM":
        self.post_replies.append(verdict)
        return self

    async def embed(self, text: str):
        return self.embed_vector

    async def chat(self, model, system, user, temperature=0.8, thinking="off",
                   max_tokens=600, provider="", images=None):
        self.calls.append({"kind": "chat", "system": system[:60], "user": user[:120]})
        # the post gate appends a JSON instruction to its user prompt
        if "只输出一个 JSON" in user or "JSON" in user[-60:]:
            content = self.post_replies.pop(0) if self.post_replies else (
                '{"decision":"pass","final_text":"","category":"normal",'
                '"recurrence":"one_off","reason":"","memo":""}'
            )
        else:
            content = self.chat_replies.pop(0) if self.chat_replies else "Me: 嗯"
        return {
            "content": content,
            "reasoning": "",
            "model": model,
            "usage": {"input_tokens": 10, "output_tokens": 5},
        }

    async def stream(self, model, system, user, temperature=0.8, thinking="off",
                     max_tokens=900, on_delta=None, provider="", images=None):
        result = await self.chat(model, system, user, temperature, thinking, max_tokens, provider, images)
        if on_delta:
            await on_delta(result["content"])
        return result


@pytest.fixture()
def fake_llm(monkeypatch):
    """Replace the real client on the App and the pipeline."""
    fake = FakeLLM()

    import newhuman.app as app_module
    import newhuman.runtime.pipeline as pipe_module

    real_init = app_module.App.__init__

    def patched_init(self, settings, send=None, bot_id="default"):
        real_init(self, settings, send=send, bot_id=bot_id)
        self.client = fake
        self.pipeline.client = fake
        self.post.client = fake

    monkeypatch.setattr(app_module.App, "__init__", patched_init)
    monkeypatch.setattr(pipe_module, "LLMClient", lambda *a, **k: fake, raising=False)
    return fake
