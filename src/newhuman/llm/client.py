# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
from __future__ import annotations

import json
import logging
import re

from openai import AsyncOpenAI

from newhuman.settings import Settings

log = logging.getLogger(__name__)

EFFORTS = {"off", "none", "minimal", "low", "medium", "high"}

_THINK = re.compile(r"<think\b.*?</think>", re.S | re.I)
_PREFIX = re.compile(
    r"^\s*(?:here'?s\s+(?:a\s+)?thinking\s*process|thinking\s*process|let\s+me\s+think|"
    r"思考过程|分析过程|reasoning)\s*[:：]?",
    re.I,
)


def strip_reasoning(text: str) -> str:
    if not text:
        return ""
    out = _THINK.sub("", text).strip()
    if _PREFIX.match(out):
        # reasoning leaked into content: prefer a trailing JSON object,
        # otherwise keep the last non-empty line (usually the real answer)
        i, j = out.rfind("{"), out.rfind("}")
        if i != -1 and j > i:
            return out[i:j + 1]
        lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
        return lines[-1] if lines else ""
    return out


def thinking_kwargs(effort: str) -> dict:
    e = (effort or "off").lower()
    if e not in EFFORTS:
        e = "off"
    body = {"thinking": {"type": "disabled" if e in ("off", "none") else "enabled"}}
    if e not in ("off", "none"):
        body["reasoning_effort"] = e
    return {"extra_body": body}


def user_content(text: str, images: list[str] | None = None):
    """OpenAI-compatible multimodal user content."""
    if not images:
        return text
    parts = [{"type": "text", "text": text}]
    for uri in images[:6]:
        parts.append({"type": "image_url", "image_url": {"url": uri}})
    return parts


class LLMClient:
    def __init__(self, settings: Settings, provider: dict | None = None):
        self.settings = settings
        if provider is None:
            from newhuman.providers import resolve_provider
            provider = resolve_provider(settings.data_root, settings, "default")
        self.provider = provider
        self.client = AsyncOpenAI(base_url=self.provider["base_url"],
                                  api_key=self.provider["api_key"] or "EMPTY")

    def _chain(self, model: str, provider: str = "") -> list[tuple[str, str]]:
        """Return [(provider_id, real_model_name), ...] resolving registry ids."""
        from newhuman.providers import resolve_model_ref
        root = self.settings.data_root
        chain: list[tuple[str, str]] = [resolve_model_ref(root, model, provider)]
        for item in (self.settings.model_fallbacks or "").split(","):
            name = item.strip()
            if not name:
                continue
            resolved = resolve_model_ref(root, name, provider)
            if resolved not in chain:
                chain.append(resolved)
        return chain

    def _client_for(self, provider_id: str) -> "LLMClient":
        """Return a client bound to provider_id (cached on this instance)."""
        cur = self.provider.get("id") or "default"
        if not provider_id or provider_id == cur:
            return self
        cache = getattr(self, "_clients", None)
        if cache is None:
            cache = {}
            self._clients = cache
        if provider_id not in cache:
            from newhuman.providers import resolve_provider
            cache[provider_id] = LLMClient(
                self.settings, resolve_provider(self.settings.data_root, self.settings, provider_id))
        return cache[provider_id]

    async def embed(self, text: str, provider: str = "") -> list[float] | None:
        """Return an embedding, or None when no embedding model is reachable."""
        ref = (self.settings.embed_model or "").strip()
        if not ref or not text.strip():
            return None
        from newhuman.providers import resolve_model_ref
        pid, model = resolve_model_ref(
            self.settings.data_root, ref,
            provider or getattr(self.settings, "embed_provider", "") or "default")
        client = self._client_for(pid)
        try:
            resp = await client.client.embeddings.create(model=model, input=text[:2000])
            return list(resp.data[0].embedding)
        except Exception:
            return None

    async def chat(self, model: str, system: str, user: str, temperature: float = 0.8,
                   thinking: str = "off", max_tokens: int = 600, provider: str = "",
                   images: list[str] | None = None) -> dict:
        last: Exception | None = None
        for pid, name in self._chain(model, provider):
            client = self._client_for(pid)
            try:
                resp = await client.client.chat.completions.create(
                    model=name,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    messages=[{"role": "system", "content": system},
                              {"role": "user", "content": user_content(user, images)}],
                    **thinking_kwargs(thinking),
                )
                msg = resp.choices[0].message
                content = strip_reasoning((getattr(msg, "content", None) or "").strip())
                reasoning = (getattr(msg, "reasoning_content", None)
                             or getattr(msg, "reasoning", None) or "")
                if not content:
                    # reasoning-only response: ask once more, explicitly
                    resp2 = await client.client.chat.completions.create(
                        model=name,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        messages=[{"role": "system", "content": system},
                                  {"role": "user", "content": user_content(
                                      user + "\n\n上一次你只输出了思考过程。这次直接给出最终结果，不要任何解释。",
                                      images)}],
                        **thinking_kwargs("off"),
                    )
                    msg2 = resp2.choices[0].message
                    content = strip_reasoning((getattr(msg2, "content", None) or "").strip())
                    if not content:
                        last = RuntimeError(f"empty content from {name}")
                        continue
                    resp = resp2
                    msg = msg2
                usage = getattr(resp, "usage", None)
                return {
                    "content": content,
                    "reasoning": reasoning,
                    "model": name,
                    "usage": {
                        "input_tokens": getattr(usage, "prompt_tokens", 0) if usage else 0,
                        "output_tokens": getattr(usage, "completion_tokens", 0) if usage else 0,
                    },
                }
            except Exception as e:  # noqa: BLE001
                last = e
                log.warning("model %s (%s) failed: %s", name, pid, e)
        raise RuntimeError(
            f"模型不可用：{model} 及其回退链均失败。"
            f"检查「供应商」页的接口地址与密钥，或在设置页更换模型名。"
        ) from last

    async def stream(self, model: str, system: str, user: str, temperature: float = 0.8,
                     thinking: str = "off", max_tokens: int = 900, on_delta=None,
                     provider: str = "", images: list[str] | None = None) -> dict:
        """Stream deltas through on_delta, return the same shape as chat()."""
        last: Exception | None = None
        for pid, name in self._chain(model, provider):
            client = self._client_for(pid)
            try:
                stream = await client.client.chat.completions.create(
                    model=name,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    stream=True,
                    stream_options={"include_usage": True},
                    messages=[{"role": "system", "content": system},
                              {"role": "user", "content": user_content(user, images)}],
                    **thinking_kwargs(thinking),
                )
                parts: list[str] = []
                reasoning_parts: list[str] = []
                usage = {"input_tokens": 0, "output_tokens": 0}
                async for chunk in stream:
                    if getattr(chunk, "usage", None):
                        usage = {
                            "input_tokens": getattr(chunk.usage, "prompt_tokens", 0) or 0,
                            "output_tokens": getattr(chunk.usage, "completion_tokens", 0) or 0,
                        }
                    choices = getattr(chunk, "choices", None) or []
                    if not choices:
                        continue
                    delta = choices[0].delta
                    text = getattr(delta, "content", None)
                    think = (getattr(delta, "reasoning_content", None)
                             or getattr(delta, "reasoning", None))
                    if think:
                        reasoning_parts.append(think)
                    if text:
                        parts.append(text)
                        if on_delta:
                            await on_delta(text)
                content = strip_reasoning("".join(parts))
                if not content:
                    retry = await client.chat(
                        model=name, provider=pid, system=system,
                        user=user + "\n\n上一次你只输出了思考过程。这次直接给出最终结果，不要任何解释。",
                        temperature=temperature, thinking="off", max_tokens=max_tokens,
                    )
                    return retry
                return {
                    "content": content,
                    "reasoning": "".join(reasoning_parts),
                    "model": name,
                    "usage": usage,
                }
            except Exception as e:  # noqa: BLE001
                last = e
                log.warning("stream %s failed: %s", name, e)
        raise RuntimeError(
            f"模型不可用：{model} 及其回退链均失败。"
            f"检查「供应商」页的接口地址与密钥，或在设置页更换模型名。"
        ) from last
