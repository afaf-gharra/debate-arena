"""OpenAI client."""

from __future__ import annotations

import os
from typing import Any

import tiktoken
from openai import AsyncOpenAI

from debate_arena.llm_clients.base import BaseLLMClient, LLMMessage, LLMResponse
from debate_arena.shared.config import ProviderConfig
from debate_arena.shared.gatekeeper import APIGatekeeper


class OpenAIClient(BaseLLMClient):
    provider_name = "openai"

    def __init__(
        self,
        config: ProviderConfig,
        gatekeeper: APIGatekeeper,
        api_key: str | None = None,
    ) -> None:
        super().__init__(config, gatekeeper)
        key = api_key or os.environ.get("OPENAI_API_KEY")
        if not key:
            raise RuntimeError("OPENAI_API_KEY is not set.")
        self._client = AsyncOpenAI(api_key=key)
        try:
            self._encoder = tiktoken.encoding_for_model(config.model)
        except KeyError:
            self._encoder = tiktoken.get_encoding("cl100k_base")

    def count_tokens(self, text: str) -> int:
        return len(self._encoder.encode(text or ""))

    async def complete(
        self,
        messages: list[LLMMessage],
        *,
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        chat = [{"role": m.role, "content": m.content} for m in messages]
        tokens_estimate = self.estimate_messages_tokens(messages)

        async def _do_call() -> Any:
            kwargs: dict[str, Any] = {
                "model": self.config.model,
                "messages": chat,
                "max_tokens": self.config.max_tokens,
                "temperature": self.config.temperature,
            }
            if tools:
                kwargs["tools"] = tools
            return await self._client.chat.completions.create(**kwargs)

        result, cost = await self.gatekeeper.call(
            self.provider_name,
            _do_call,
            timeout_seconds=self.config.request_timeout_seconds,
            tokens_estimate=tokens_estimate,
            tokens_used=lambda r: (
                r.usage.prompt_tokens if r.usage else 0,
                r.usage.completion_tokens if r.usage else 0,
            ),
        )

        text = (result.choices[0].message.content or "").strip()
        return LLMResponse(
            text=text,
            tokens_in=result.usage.prompt_tokens if result.usage else 0,
            tokens_out=result.usage.completion_tokens if result.usage else 0,
            cost_usd=cost,
            provider=self.provider_name,
            model=self.config.model,
            raw=result,
        )
