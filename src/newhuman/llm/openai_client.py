from __future__ import annotations

import logging

from openai import OpenAI

from newhuman.settings import Settings

log = logging.getLogger(__name__)


class OpenAIClient:
    """OpenAI-compatible chat client with an ordered model fallback chain."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.client = OpenAI(
            base_url=settings.openai_base_url,
            api_key=settings.openai_api_key or "EMPTY",
        )

    def chat(self, model: str, system: str, user: str, temperature: float = 0.8) -> str:
        chain = self._chain(model)
        last_error: Exception | None = None
        for name in chain:
            try:
                kwargs: dict = {
                    "model": name,
                    "temperature": temperature,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                }
                if self.settings.disable_thinking:
                    kwargs["extra_body"] = {"thinking": {"type": "disabled"}}
                resp = self.client.chat.completions.create(**kwargs)
                return (resp.choices[0].message.content or "").strip()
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

    def _chain(self, model: str) -> list[str]:
        """Explicit model first, then configured fallbacks, de-duplicated."""
        ordered: list[str] = [model]
        for item in self.settings.model_fallbacks.split(","):
            name = item.strip()
            if name and name not in ordered:
                ordered.append(name)
        return ordered
