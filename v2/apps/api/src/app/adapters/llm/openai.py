"""OpenAI-compatible LLM adapter using httpx.

Raises a recognizable ``LLMAdapterError`` on any failure — never silently
returns an empty result.  The API layer maps it to problem+json 502/503.
"""

from __future__ import annotations

from typing import Any

import httpx

from app.domain.turn import LLMResult


class LLMAdapterError(RuntimeError):
    """Recognizable LLM transport/configuration failure."""

    def __init__(self, message: str, *, status_hint: int = 502) -> None:
        super().__init__(message)
        self.status_hint = status_hint


class OpenAILLMAdapter:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        *,
        provider: str = "default",
        timeout: float = 30.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if not base_url:
            raise LLMAdapterError("No provider base_url configured", status_hint=503)
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.provider = provider
        self._client = client

    async def generate(self, system: str, user: str) -> LLMResult:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        headers = {
            "Authorization": f"Bearer {self.api_key or 'EMPTY'}",
            "Content-Type": "application/json",
        }
        url = f"{self.base_url}/chat/completions"
        try:
            if self._client is not None:
                response = await self._client.post(url, json=payload, headers=headers)
            else:
                async with httpx.AsyncClient(timeout=30.0) as client:
                    response = await client.post(url, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            raise LLMAdapterError(f"LLM transport error: {exc}") from exc
        if response.status_code >= 500:
            raise LLMAdapterError(f"LLM upstream error {response.status_code}", status_hint=503)
        if response.status_code >= 400:
            raise LLMAdapterError(
                f"LLM request error {response.status_code}: {response.text[:200]}"
            )
        try:
            body = response.json()
            text = body["choices"][0]["message"]["content"] or ""
            model = str(body.get("model") or self.model)
            usage = body.get("usage") or {}
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMAdapterError(f"Malformed LLM response: {exc}") from exc
        return LLMResult(
            text=str(text).strip(),
            model=model,
            usage={
                "input_tokens": int(usage.get("prompt_tokens") or 0),
                "output_tokens": int(usage.get("completion_tokens") or 0),
            },
        )
