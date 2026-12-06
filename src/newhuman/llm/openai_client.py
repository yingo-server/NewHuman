from __future__ import annotations

import logging

from openai import OpenAI

from newhuman.llm.sanitize import strip_reasoning
from newhuman.settings import Settings

log = logging.getLogger(__name__)

_EFFORTS = {"off", "none", "minimal", "low", "medium", "high"}


class OpenAIClient:
    """OpenAI-compatible client with model fallback, reasoning control and capture."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.client = OpenAI(
            base_url=settings.openai_base_url,
            api_key=settings.openai_api_key or "EMPTY",
        )

    def chat(self, model: str, system: str, user: str, temperature: float = 0.8,
             thinking: str = "off", max_tokens: int = 600) -> str:
        return self.chat_ex(model, system, user, temperature, thinking, max_tokens)["content"]

    def chat_ex(
        self,
        model: str,
        system: str,
        user: str,
        temperature: float = 0.8,
        thinking: str = "off",
        max_tokens: int = 900,
    ) -> dict:
        """Return content plus the raw reasoning trace (for debugging only)."""
        chain = self._chain(model)
        last_error: Exception | None = None
        for name in chain:
            try:
                resp = self.client.chat.completions.create(
                    model=name,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    **self._thinking_kwargs(thinking),
                )
                msg = resp.choices[0].message
                raw = (getattr(msg, "content", None) or "").strip()
                reasoning = (
                    getattr(msg, "reasoning_content", None)
                    or getattr(msg, "reasoning", None)
                    or ""
                )
                cleaned = strip_reasoning(raw)
                if not cleaned:
                    last_error = RuntimeError(f"empty content from {name}")
                    log.warning("model %s returned reasoning only", name)
                    continue
                return {
                    "content": cleaned,
                    "reasoning": reasoning.strip(),
                    "model": name,
                }
            except Exception as e:  # noqa: BLE001 - fallback is the whole point
                last_error = e
                log.warning("model %s failed: %s", name, e)
        raise RuntimeError(f"all models failed: {chain}") from last_error

    def embed(self, text: str) -> list[float]:
        resp = self.client.embeddings.create(model=self.settings.embed_model, input=text)
        return list(resp.data[0].embedding)

    @staticmethod
    def _thinking_kwargs(thinking: str) -> dict:
        effort = (thinking or "off").lower()
        if effort not in _EFFORTS:
            effort = "off"
        if effort in {"off", "none"}:
            return {"extra_body": {"thinking": {"type": "disabled"}, "reasoning_effort": "none"}}
        return {"extra_body": {"thinking": {"type": "enabled"}, "reasoning_effort": effort}}

    def _chain(self, model: str) -> list[str]:
        ordered: list[str] = [model]
        for item in self.settings.model_fallbacks.split(","):
            name = item.strip()
            if name and name not in ordered:
                ordered.append(name)
        return ordered
