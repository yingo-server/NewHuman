from __future__ import annotations

import logging

from openai import OpenAI

from newhuman.llm.sanitize import strip_reasoning
from newhuman.settings import Settings

log = logging.getLogger(__name__)

_EFFORTS = {"off", "none", "minimal", "low", "medium", "high"}


class OpenAIClient:
    """OpenAI-compatible chat client with model fallback and reasoning control."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.client = OpenAI(
            base_url=settings.openai_base_url,
            api_key=settings.openai_api_key or "EMPTY",
        )

    def chat(
        self,
        model: str,
        system: str,
        user: str,
        temperature: float = 0.8,
        thinking: str = "off",
    ) -> str:
        chain = self._chain(model)
        last_error: Exception | None = None
        for name in chain:
            try:
                resp = self.client.chat.completions.create(
                    model=name,
                    temperature=temperature,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    **self._thinking_kwargs(thinking),
                )
                msg = resp.choices[0].message
                raw = (getattr(msg, "content", None) or "").strip()
                cleaned = strip_reasoning(raw)
                if not cleaned:
                    # Only reasoning came back; unusable, try the next model.
                    last_error = RuntimeError(f"empty content from {name}")
                    log.warning("model %s returned reasoning only", name)
                    continue
                return cleaned
            except Exception as e:  # noqa: BLE001 - fallback is the whole point
                last_error = e
                log.warning("model %s failed: %s", name, e)
        raise RuntimeError(f"all models failed: {chain}") from last_error

    def embed(self, text: str) -> list[float]:
        resp = self.client.embeddings.create(
            model=self.settings.embed_model,
            input=text,
        )
        return list(resp.data[0].embedding)

    @staticmethod
    def _thinking_kwargs(thinking: str) -> dict:
        effort = (thinking or "off").lower()
        if effort not in _EFFORTS:
            effort = "off"
        if effort in {"off", "none"}:
            return {
                "extra_body": {
                    "thinking": {"type": "disabled"},
                    "reasoning_effort": "none",
                }
            }
        return {
            "extra_body": {
                "thinking": {"type": "enabled"},
                "reasoning_effort": effort,
            }
        }

    def _chain(self, model: str) -> list[str]:
        ordered: list[str] = [model]
        for item in self.settings.model_fallbacks.split(","):
            name = item.strip()
            if name and name not in ordered:
                ordered.append(name)
        return ordered
