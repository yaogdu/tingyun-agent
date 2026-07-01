from __future__ import annotations

import httpx

from src.config import LlmConfig, get_settings
from src.models import ChatMessage


class DeepSeekClient:
    def __init__(self, config: LlmConfig | None = None) -> None:
        self.settings = get_settings()
        self.config = config or self.settings.llm
        self.api_key = self.config.api_key

    async def chat(self, *, system_prompt: str, user_prompt: str, history: list[ChatMessage] | None = None) -> str:
        if not self.api_key or self.api_key == "replace-me":
            raise RuntimeError("missing DeepSeek api key")
        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        for item in (history or [])[-2:]:
            messages.append({"role": item.role, "content": item.content})
        messages.append({"role": "user", "content": user_prompt})

        endpoint = self.config.base_url.rstrip("/") + "/chat/completions"
        async with httpx.AsyncClient(timeout=self.config.timeout_seconds) as client:
            response = await client.post(
                endpoint,
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                json={
                    "model": self.config.model,
                    "messages": messages,
                    "temperature": self.config.temperature,
                },
            )
            response.raise_for_status()
            payload = response.json()
            return str(payload["choices"][0]["message"]["content"]).strip()
