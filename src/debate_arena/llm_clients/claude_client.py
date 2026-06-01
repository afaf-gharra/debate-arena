"""Anthropic (Claude) client."""

from __future__ import annotations

import os
from typing import Any

import anthropic

from debate_arena.llm_clients.base import BaseLLMClient, LLMMessage, LLMResponse
from debate_arena.shared.config import ProviderConfig
from debate_arena.shared.gatekeeper import APIGatekeeper


class ClaudeClient(BaseLLMClient):
    provider_name = "claude"

    def __init__(
        self,
        config: ProviderConfig,
        gatekeeper: APIGatekeeper,
        api_key: str | None = None,
    ) -> None:
        super().__init__(config, gatekeeper)
        key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set.")
        self._client = anthropic.AsyncAnthropic(api_key=key)

    def count_tokens(self, text: str) -> int:
        # Cheap heuristic: ~4 chars per token. Avoids extra network call.
        return max(1, len(text) // 4)

    @staticmethod
    def _split_system(messages: list[LLMMessage]) -> tuple[str, list[dict[str, str]]]:
        system_parts: list[str] = []
        chat: list[dict[str, str]] = []
        for m in messages:
            if m.role == "system":
                system_parts.append(m.content)
            else:
                chat.append({"role": m.role, "content": m.content})
        return "\n\n".join(system_parts), chat

    async def complete(
        self,
        messages: list[LLMMessage],
        *,
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        system, chat = self._split_system(messages)
        tokens_estimate = self.estimate_messages_tokens(messages)

        async def _do_call() -> anthropic.types.Message:
            kwargs: dict[str, Any] = {
                "model": self.config.model,
                "max_tokens": self.config.max_tokens,
                "temperature": self.config.temperature,
                "system": system,
                "messages": chat,
            }
            if tools:
                kwargs["tools"] = tools
            return await self._client.messages.create(**kwargs)

        result, cost = await self.gatekeeper.call(
            self.provider_name,
            _do_call,
            timeout_seconds=self.config.request_timeout_seconds,
            tokens_estimate=tokens_estimate,
            tokens_used=lambda r: (r.usage.input_tokens, r.usage.output_tokens),
        )

        text_chunks: list[str] = []
        for block in result.content:
            block_type = getattr(block, "type", None)
            if block_type == "text":
                text_chunks.append(block.text)
        return LLMResponse(
            text="".join(text_chunks).strip(),
            tokens_in=result.usage.input_tokens,
            tokens_out=result.usage.output_tokens,
            cost_usd=cost,
            provider=self.provider_name,
            model=self.config.model,
            raw=result,
        )
