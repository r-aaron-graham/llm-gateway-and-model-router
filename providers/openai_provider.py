"""Optional Chat Completions adapter with explicit model selection."""

from __future__ import annotations

import os

import httpx

from .base import BaseProvider, ProviderError, ProviderUnavailable


class OpenAIProvider(BaseProvider):
    name = "openai"
    description = "OpenAI Chat Completions (requires a key and model)"
    _api_url = "https://api.openai.com/v1/chat/completions"

    async def generate(self, prompt: str) -> str:
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        model = os.getenv("OPENAI_MODEL", "").strip()
        if not api_key or not model:
            raise ProviderUnavailable()

        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": "You are a helpful assistant."},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.0,
            "max_tokens": 100,
        }
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    self._api_url, json=payload,
                    headers={"Authorization": f"Bearer {api_key}"},
                )
                response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
        except httpx.TimeoutException as exc:
            raise TimeoutError() from exc
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError() from exc

        if not isinstance(content, str) or not content.strip():
            raise ProviderError()
        return content.strip()
