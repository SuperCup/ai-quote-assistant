from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import httpx

from quote_assistant.config import Settings


@dataclass(slots=True)
class LlmResponse:
    content: str
    model: str
    provider: str


class LlmProvider(Protocol):
    async def complete_json(self, system_prompt: str, user_prompt: str) -> LlmResponse:
        ...


class OpenAICompatibleProvider:
    def __init__(self, provider: str, base_url: str, api_key: str, model: str) -> None:
        self.provider = provider
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model

    async def complete_json(self, system_prompt: str, user_prompt: str) -> LlmResponse:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0,
        }
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=payload,
            )
            response.raise_for_status()
        data = response.json()
        content = data["choices"][0]["message"]["content"]
        return LlmResponse(content=content, model=self.model, provider=self.provider)


class NullLlmProvider:
    async def complete_json(self, system_prompt: str, user_prompt: str) -> LlmResponse:
        return LlmResponse(content="{}", model="none", provider="none")


def build_llm_provider(settings: Settings) -> LlmProvider:
    provider = settings.llm_provider.lower()
    if provider == "deepseek" and settings.deepseek_api_key:
        return OpenAICompatibleProvider(
            provider="deepseek",
            base_url=settings.deepseek_base_url,
            api_key=settings.deepseek_api_key,
            model=settings.deepseek_model,
        )
    if provider == "kimi" and settings.kimi_api_key:
        return OpenAICompatibleProvider(
            provider="kimi",
            base_url=settings.kimi_base_url,
            api_key=settings.kimi_api_key,
            model=settings.kimi_model,
        )
    return NullLlmProvider()
