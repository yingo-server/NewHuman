from __future__ import annotations

from openai import OpenAI

from newhuman.settings import Settings


class OpenAIClient:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.client = OpenAI(
            base_url=settings.openai_base_url,
            api_key=settings.openai_api_key or "EMPTY",
        )

    def chat(self, model: str, system: str, user: str, temperature: float = 0.8) -> str:
        resp = self.client.chat.completions.create(
            model=model,
            temperature=temperature,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        return (resp.choices[0].message.content or "").strip()

    def embed(self, text: str) -> list[float]:
        resp = self.client.embeddings.create(
            model=self.settings.embed_model,
            input=text,
        )
        return list(resp.data[0].embedding)
