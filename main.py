"""FastAPI gateway for local and explicitly configured remote providers."""

from __future__ import annotations

import asyncio
import os

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

from providers import get_provider, list_providers
from providers.base import ProviderError, ProviderUnavailable


class GenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prompt: str = Field(min_length=1, max_length=16_000)
    provider: str | None = Field(default=None, min_length=1, max_length=64)

    @field_validator("prompt", "provider")
    @classmethod
    def reject_blank(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Must contain non-whitespace text")
        return value


class GenerateResponse(BaseModel):
    provider: str
    completion: str


app = FastAPI(title="LLM Gateway", version="0.1.0")


@app.get("/providers")
def providers() -> dict[str, str]:
    """List registered adapters, including ones that still need configuration."""
    return {name: provider.description for name, provider in list_providers().items()}


@app.post("/generate")
async def generate(req: GenerateRequest) -> GenerateResponse:
    """Return a completion only after a successful provider call."""
    name = req.provider or os.environ.get("DEFAULT_PROVIDER", "local")
    provider = get_provider(name)
    if provider is None:
        raise HTTPException(status_code=404, detail="Unknown provider")

    try:
        completion = await asyncio.wait_for(provider.generate(req.prompt), timeout=30)
        if not isinstance(completion, str) or not completion.strip():
            raise ProviderError()
    except ProviderUnavailable:
        raise HTTPException(status_code=503, detail="Provider is not configured") from None
    except TimeoutError:
        raise HTTPException(status_code=504, detail="Provider timed out") from None
    except ProviderError:
        raise HTTPException(status_code=502, detail="Provider request failed") from None
    except Exception:
        # Never include an adapter exception or upstream response in the HTTP body.
        raise HTTPException(status_code=500, detail="Internal provider error") from None

    return GenerateResponse(provider=name, completion=completion)
