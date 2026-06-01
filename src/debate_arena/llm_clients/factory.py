"""Factory: maps provider id (from config) to a concrete LLM client class."""

from __future__ import annotations

from collections.abc import Callable

from debate_arena.llm_clients.base import BaseLLMClient
from debate_arena.llm_clients.claude_client import ClaudeClient
from debate_arena.llm_clients.openai_client import OpenAIClient
from debate_arena.shared.config import load_setup
from debate_arena.shared.gatekeeper import APIGatekeeper

CLIENT_REGISTRY: dict[str, Callable[..., BaseLLMClient]] = {
    "claude": ClaudeClient,
    "openai": OpenAIClient,
}


def make_client(provider: str, gatekeeper: APIGatekeeper) -> BaseLLMClient:
    if provider not in CLIENT_REGISTRY:
        raise ValueError(
            f"Unknown provider {provider!r}. Registered: {sorted(CLIENT_REGISTRY)}"
        )
    setup = load_setup()
    if provider not in setup.providers:
        raise ValueError(f"Provider {provider!r} not configured in setup.json.")
    return CLIENT_REGISTRY[provider](setup.providers[provider], gatekeeper)
