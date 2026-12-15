"""Exercise the HTTP flow without a model, API credentials or network access."""

from .base import BaseProvider


class LocalProvider(BaseProvider):
    name = "local"
    description = "Deterministic test adapter that reverses the prompt"

    async def generate(self, prompt: str) -> str:
        return f"[LOCAL RESPONSE] {prompt[::-1]}"
